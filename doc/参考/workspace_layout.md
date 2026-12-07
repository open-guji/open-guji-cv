# 工作区目录约定（一本书 = 一个数据仓）

> 2026-09-15 立。**本篇是布局的人读正本**；代码正本是
> `open_guji_cv/core/workspace.py` 顶部的 docstring 与其中的 `*_REL` 常量——
> 改布局要**先改那边、再改这里**，两边不一致时以代码为准。
>
> **2026-12-05 老总仓下线**：下面的「2026-09-20 迁仓」已成历史——各书早已一书一仓（`guji-workspace` 组织下，仓根即工作区），`open-guji/guji-workspace` 不再使用。
> **2026-09-20 迁仓（历史）**：各书工作区曾并入 `guji-workspace` 一个仓（`open-guji/guji-workspace`），
> 一部书一个目录，目录名 = `<book-index id>-<书名>`，如
> `96mid1ogzk-欽定四庫全書總目武英殿刻本`。`GUJI_WORKSPACE` / `-w` 指到**书目录**那一层，
> 书目录内部结构不变。`products/`、`cache/`、`output/glyph.db` 仍不进 git（见书目录的
> `.gitignore`），换机器要重跑或另行拷贝。控制台 URL 的短 id 由书目录下的
> `workspace.yaml` 的 `id:` 决定——本仓目录名不以 `-workspace` 结尾，不写这个文件
> URL 上就是一整串中文。
>
> 四个工作区（`siku-zongmu` / `beixingrilu` / `yiwenzhi` / `beixing-guben`）已按此对齐；
> 各自当下状态与迁移记账在 overview 仓
> `项目进展/图片初步数字化/进度/总览/08-工作区目录约定.md`。

## 一、一句话

**工作区 = 一本书（或一套书）的数据仓，引擎仓不落任何一本书的数据。**

目录名不是随便起的：`core/workspace.py` 的 `*_REL` 常量按这些相对路径去找库、
产物、语料、裁决；控制台**只认工作区总目录（`guji console --workspaces-root`）下有 `books/*.yaml` 的子目录**，
少这一样它根本不出现在工作区列表里。控制台没有「默认工作区」，不读 `GUJI_WORKSPACE`（2026-09-30）。

## 二、标准布局

> **2026-10-19 起（GUJI-608）**：下表标「中心库」的数据**不再放在工作区里**，也不进 git。它们在中心库，
> 本机的副本在工作区外的数据目录 `$GUJI_DATA_HOME/<分支>/<工作区 id>/`（缺省 `~/.guji-data`），布局同下表；
> 工作区根只留 `workspace.yaml` 和标记 `.central.json`。旧工作区用 `guji db migrate -w <工作区>` 迁一次，
> 之后 `guji db pull` / `guji db push` 同步，细则见 [datastore.md](datastore.md) 第六节。`core/workspace.py`
> 的路径函数见到标记就指向数据目录，代码里不许从工作区根直接拼这些目录（守卫 `tests/guards/test_central_paths.py`）。

| 路径 | 内容 | 存哪 | 由谁写 |
|---|---|---|---|
| `books/<book>.yaml` | 册配置（版式字段、raw_dir、语料引用） | **中心库** | 人 |
| `workspace.yaml` | 可选。写 `id:` 覆盖控制台 URL 里的工作区 id（默认 = 目录名去掉 `-workspace`） | 工作区＋中心库 | 人 |
| `data_full/<book>_scan/` | **原始扫描页**，永不改写 | 看体积 | `guji import-pdf` |
| `data_full/<book>/` | **逻辑页**（分页后；不分页就等于扫描页）+ `manifest.json` 记来源 | 看体积 | `guji split` |
| `source/` | 原始来源档：PDF、docx、校對本 txt 等**没进管线的东西** | 否（体积） | 人 |
| `corpus/<name>.txt` | 整理本 / 校對本语料（`align_ref` 读） | 是 | 人 |
| `output/glyph_store/` | **本书字形库真源**（PNG + JSONL），不可再生 | **中心库**（图在 R2） | `admit_instance` |
| `output/glyph.db` | 库的 SQLite 索引，可从 store + 共享库重建 | **否** | 引擎 |
| `products/<book>/<step>/` | 数值产物，可重算 | 否 | 引擎 |
| `cache/<book>/<kind>/` | 派生图像 LRU 缓存（按页戳 `_stamps.json` 自检；产物外部换入后要 `guji cache verify` / 清掉，见 `products/cache.py` 模块头） | 否 | 引擎 |
| `review/batches/` | 人裁批次登记 | 中心库 | 控制台 |
| `feedback/{events,consumed}/` | 裁定事件日志与消费记账 | 中心库 | 控制台 |
| `feedback/verdicts/<shard>/` | 裁决表（导入测试集从这里挑） | 中心库 | 引擎 |
| `config/crop_exclusions.jsonl` | 图块排除名单（`config/` 下人工配置都是） | 中心库 | 人 |
| `reports/<book>/` | 对账 / 评测报告 | 是 | 脚本 |
| `scripts/` | **只放这本书专用**的一次性脚本；通用的归引擎仓 | 是 | 人 |
| `bench/` | 可选。这本书的评测台（口径正本在 overview，这里只放实现） | 是 | 人 |
| `README.md` `.gitignore` | 必备 | 是 | 人 |

两个最容易放错的：

- **`source/` 不是 `data_full/`**。管线读的原图目录只有 `data_full/`，
  两个名字只差一截，放错了引擎**静默读不到**（yiwenzhi 原来把 PDF 放在 `data/`，
  统一时改名 `source/` 就是这个原因）。
- **`scripts/` 只放本书专用的**。通用打分器、通用导出器写在这里，第二本书就得
  复制一份——那种东西归引擎仓。

## 三、字库与模型存哪（三层）

字形数据按**能不能确定性重建**和**属不属于某一本书**分三层，落三个地方。
这是 `export_store` 跳过 `kind='font'`、`models/` 进 Git 这些既有行为背后的同一条线。

| 层 | 是什么 | 落点 | 进 Git | 判据 |
|---|---|---|---|---|
| **A 通用源料** | 字体档（Jigmo / I.Ming…）、字表、CNN / U-Net 权重 | **引擎仓** `fonts/` `models/` `config/fonts/manifest.json` | 是 | 与书无关，所有书共用；字体档是真源、字形图可由它确定性重生成 |
| **B 共享字形库** | 字体渲染出来的 `kind='font'` 字形；将来若有跨书通用的刻例库也在此 | **引擎仓的 A 层 + 各工作区本地重建**（现状）；见 §3.2 待办 | 图不进（可再生） | 可由 A 层 + 字表确定性重建，几万张 PNG 进 Git 只会撑爆仓库 |
| **C 本书字形** | 这本书的刻例 / 印例，人裁确认过的那些 | **工作区** `output/glyph_store/` | **是** | 不可再生的人工产出；且只属于这一本书 |

三层在 SQLite 索引 `output/glyph.db` 里**汇合**，按 `sources.kind` /
`edition_tag` 分域（`font:iming` / `modern:bxrl` / 刻本 `edition_tag`），
检索时 `GlyphDB.query(editions=[...], kinds=[...])` 可以只挑其中一两个域比对，
命中结果自带 `edition_tag`/`kind`，说明字形出自哪个库。**索引本身永远不是真源**，
`glyph.db` 一律不进 Git，clone 之后重建：

```bash
# C 层：从工作区真源重建
guji glyph-db rebuild   # 带 book 的命令用 -w <workspace>（2026-09-20 起必填，见下）
# B 层：从引擎仓字体档重新渲染（四核约 15 分钟）
guji glyph-db import-font
```

### 3.1 一本书的字形什么时候「入库」

用户定的次序是**先落工作区、整理完才正式入库**，对应到现有机制：

1. **在工作区里长**：跑管线、播种、人裁，`admit_instance` 往这本书的
   `output/glyph_store/` 写。此时它是 `edition_tag = <本书>` 的一个域，
   只有这本书在用——错了、重跑了、推翻了，代价只在这个工作区内。
2. **整理完**（这本书的字形审过、撤库重放做完、`glyphdb-audit` 体检过）
   才谈得上「升格成跨书可用」。**这一步现在还没有机制**——见下。

### 3.2 待办：B 层还没有「共享刻例库」这个东西

现状是 B 层只有字体渲染字形。**跨书共享的刻例库尚不存在**：`siku-zongmu` 的
16,557 条刻例只在它自己的工作区里，第二本刻本书用不到。要做需要三件事，都还没做：

- 一个**独立的共享库仓**（如 `open-guji-glyphlib`），装升格后的 `glyph_store/`；
- 一条**升格命令**（工作区 store → 共享库，带来源书、审过的证据、不可反悔的记账）；
- `glyph_db_path()` 解析时**挂载多个 store**（现在只挂工作区那一个）。

在这条路修通之前，跨书复用只能靠「把另一本书的 store 手工指过去」，
而 `GUJI_GLYPH_STORE` 只接受一个路径——**别指望它能同时挂两个**。

### 3.3 例外：库在 db 里、没有 store 的书

北行日錄的库是**字体模板 + 播种**长出来的，`patch_png` 直接内嵌在
`output/glyph.db` 里、**没有独立的 `glyph_store/`**——对那本书 db 事实上就是真源，
而它不进 Git。这是一个**已知缺口**：db 可以重跑播种重建（上一次 25 分钟起步），
但**人裁回流的改判不在重建路径里**，丢了就是丢了。处置见 overview 那篇 §四.2。

> **2026-09-26 实测更正**（本机盘点 `D:\workspace\beixingrilu-workspace`）：北行日錄**现代排印本**的 db 里
> `human` = 0、`events` = 0，24,884 条全是 align 播种（20,683）＋字体渲染（4,201），**可以重建**；该书两轮人裁在
> `config/confusable_human.json`（本仓）与 overview `报告/北行日錄校對本订正清单.md`。store 已导出（align 20,683 条），
> 工作区仍不在任何仓（无 book-index ID）。
>
> ⚠️ **只读导出的坑**：`GlyphDB()` 打开老库会跑 `_migrate()` 加列，**会写库**。要不动原库地导出，先拷一份字节副本，
> `GUJI_GLYPH_DB` 指副本再 `glyph-db export`（`ops/central_glyph.export_db`）。

新书不要走这条路：**播种进库之后就 `glyph-db export` 出 store**，
让真源是文本 + PNG，db 退回成可重建的索引。

## 四、纪律

- **字形库是不可再生的人工产出。** 改判走「撤库 + 重放」，不要直接覆盖——
  `admit_instance` 的幂等闸是防重复入库的，不是改判入口（这个坑咬过三次）。
- **同步真源用 `guji db sync -w <工作区>`**（2026-10-19 起，GUJI-608/611；runbook S14）：glyph.db 改过先导出成账本，
  再与中心库合并、推送；不再提交进 guji-workspace git（它只存原图）。旧的 `guji store commit` 的 git 路径、
  `scripts/glyph_store_sync.py`（服务器定时器）、`scripts/snapshot_glyph_store.py` 已退役。
- **字形与释读分开存**：`shape` 进字形索引，`reading` 进释读列，
  整理本字永远不覆盖 `char`。
- **库路径变了产物就该过期**——`glyph_match` / `seed_admit` 的指纹带库指纹，
  换库等于换了上游。这是对的，不是 bug。
- **`open-guji-dataset`（测试集仓）不在这张图里**：运行时不读不写，
  只放显式导入的标注。人裁先落工作区 `feedback/`，显式导入才进测试集。

## 五、开新书

```bash
mkdir <book>-workspace && cd <book>-workspace
mkdir -p books corpus source data_full output products cache \
         review/batches feedback/{events,consumed,verdicts} config reports scripts
# README.md / .gitignore 照抄 guji-workspace 里已有的书那份，删掉它专有的行
git init
```

册名与册号（2026-11-02 统一）：册号位数按全书册数定、全书统一、最少 2 位（99 册以内 `01`，100 册起 `001`），
新书册名就用这个纯数字号；基础配置 `config/book_defaults.yaml` 写 `book_id`、`book_title`、`book_edition`、`volume_width`，
R2 页表、book-text 章号、进度表都由 `core/volume_id.py` 从这些字段生成。规矩全文见 guji-manager `doc/参考/册配置.md`「册号」。

然后写 `books/<book>.yaml`（字段见 `core/book.py` 的 `BookSpec`；
现代印刷链的新字段见 `modern_print_pipeline.md` §二），
`guji import-pdf` 把 PDF 抽成 `data_full/<book>_scan/`，
需要分页再 `guji split <book>`。控制台起来后该工作区就会出现在列表里。

**跑正式管线之前先标一下书级先验**（任务卡 #54 第8条）：`period_prior` 没配、
又碰上空栏页（栏内无字，页级周期推不出来）会被 Step2 交接闸直接拦下，报错里
现在会提示这条命令，也记在这里免得现翻代码：

```bash
guji calibrate <book> -w <该书工作区> --pages all --with-bottom-gap   # bottom_gap 要读整册原图，慢，正式开书建议顺手一起量
# 把测出来的 period_prior（/ bottom_gap）抄进 books/<book>.yaml
```

`--with-bottom-gap` 不给也行——`bottom_gap` 只是 Step1 下版框救援的可选先验，缺了
不影响正常页；但 `period_prior` 缺了会让空栏页整页报错，新书务必先测一遍。

### 抽原图的两个坑（`import-pdf` 已内建拦截，但要看它的告警）

1. **页框 pt 数 ≠ 内嵌图像素数**时，按页框渲染会**静默降分辨率**。
   北行日錄刻本那两个 PDF 页框 672×562 pt、内嵌图 2801×2343 px，
   旧实现抽出来只有 1/4.17，字身 71px → 17px。
   现在默认 `--mode embedded`（直接取内嵌像素）；显式 `--mode render` 时若
   渲染结果小 >1.2 倍会告警并算出该用的 `--dpi`。**矢量/文字 PDF 才该用 render。**
2. **JPEG2000 末 tile 残缺 → MuPDF 给一张全白图并且 exit 0**（静默坏页）。
   现在内嵌路径解不开会自动截断末 SOT 补 EOC 抢救，并提示务必目视核对。

抽完**一定要看它的逐页体检**：近乎全白/全黑的页、全目录尺寸不一致都会报出来。
**全白页 exit 0 是最难发现的一类坏数据**——它会一路往下跑，到 Step3 才莫名其妙零列。

### 筒子页（一整版两个半叶）不必先分页

`beixing-guben`（北行日錄知不足齋叢書刻本）实测：**整版直接跑就行**，
Step2 一行没改，19/20 列过闸。因为 `page_column_windows` 把列定义成**相邻两条
`verticals` 之间**，版心两侧的书口栏线在它眼里就是普通界行；上下版框虽名义上
左右半叶各一条，实测两半**几乎共线**（版心处 y 差 0.1~8.9px，远小于
`column_bounds` 已在处理的 14.5px 锚点漂移），一条 `HLine` 够用。

代价是**版心占掉一个列位**（该书 `expected_cols: 20` = 10 + 版心 + 10），
下游必须把它排除在正文之外。**判法只能用位置**（跨版框中点的那一列，8 页全中、
离中点 −8~+5px）；「列内最长空白段」「列内墨占比」两个统计判据**是负结果**——
卷题页/卷末页的短正文列比版心更空，8 页里 3 页认错。

**已落地**（2026-09-15）：刻本链补了列类型概念，照现代链
`products/kinds/line_index.py` 的 `LineRec.kind` 那套——

- 册配置写 `leaf_layout: folio`（见 `BookSpec.leaf_layout`）；
- Step1 `border_detect` 也产 `line_index`，逐列标 `body | margin | edge`
  （判据与两条负结果见 `utils/column_types.py` 的 docstring）；
- Step2 闸新增 **L0c 列级**拒因，把版心/页边拒在正文外，并剔出页级
  period/ref_w 共识。拒因写「版式如此」而不是「列宽偏离」。

一页一个半叶的书（`leaf_layout: single`，默认）只会标出 `edge`，其余全 `body`
——zongmu vol01 实测 9/9 全 body、过闸 9/9、period 114/116 不变。

北行日錄刻本全书 54 页：54/54 页恰好标出 1 个版心，过闸中位 18/20，
页级 period 中位 71.0（版式真值 70.6）。

## CLI 的工作区参数（2026-09-20 起）

凡带 `book` 位置参数的命令（pipeline / step / status / preclean / binarize / split / …）
**必填 `-w/--workspace <仓根>`**，不再读 `GUJI_WORKSPACE` 环境变量兜底：

```
python -m open_guji_cv pipeline keben_body_v2 bxgb --from row_segment --pages all -w "D:/workspace/guji-workspace/988g7gsqhd-北行日錄清乾隆道光間長塘鮑氏刊知不足齋叢書之一"
# 2026-09-20 晚迁入 guji-workspace；-w 给书目录的实际路径（scripts/ws.py 已不存在）
```

不给报参数错；给了先校验 `<仓根>/books/<book>.yaml` 存在，再把解析结果写进 `GUJI_WORKSPACE`
供下游用。环境变量若已设且指向别处，以 `-w` 为准并提示。为什么：环境变量漏设时册定义找
不到（好歹会炸），设错时产物**静默写到别的工作区**——2026-09-19 一天里两次栽在这上面
（一次后台起跑时变量没带上，一次指着上一本书）。控制台的跑批工单本来就记着工作区，
`JobSpec.argv()` 会把它作为 `--workspace` 传给子进程。

不带 book 的命令（console / cache / runs / gold …）和 `scripts/` 下的离线台子仍走
`GUJI_WORKSPACE`。

**例外（任务卡 #54 第10条，2026-09-27）**：`status`／`collate` 只读、不写产物——
认 `GUJI_WORKSPACE` 兜底顶多让人看错一份报告，不会像 `pipeline`/`step` 那样把真
产物静默写进错的工作区，所以这两条命令缺 `-w` 时会退回 `GUJI_WORKSPACE`（会打印
「未给 -w，退回 GUJI_WORKSPACE=…」，不悄悄用）。其余带 `book` 的命令不受影响，
仍是上面这条硬规矩：缺 `-w` 直接报错。

### 环境变量各管什么路径（任务卡 #54 第10条）

`GUJI_PRODUCTS_DIR` 只管 `products_root()`，`GUJI_WORKSPACE` 管的是**一整个工作区**
（其余环境变量没设时的默认落点都跟着它）——两套东西管的范围不一样，容易以为
设了其中一个另一个也跟着变。正本是 `core/workspace.py`，这张表只是速查：

| 环境变量 | 管什么（`core.workspace` 里的函数） | 没设时退到哪 |
|---|---|---|
| `GUJI_WORKSPACES_ROOT` | **只给控制台**：工作区总目录（等价 `guji console --workspaces-root`），其下有 `books/` 的子目录可在页面里选；控制台**不读** `GUJI_WORKSPACE` | 没给则控制台拒绝启动 |
| `GUJI_WORKSPACE` | 工作区仓根本身（`workspace_root()`）；CLI/脚本/测试用，控制台不读；下面各条「没设时」全部以它为基准 | 仓内默认根（引擎仓自己的 `output/`、`corpus/` 等，只够跑单测） |
| `GUJI_GLYPH_DB` | 字形库 SQLite 索引路径（`glyph_db_path()`） | `<workspace>/output/glyph.db` |
| `GUJI_GLYPH_STORE` | 字形库真源 PNG+JSONL 目录（`glyph_store_path()`） | `<workspace>/output/glyph_store` |
| `GUJI_PRODUCTS_DIR` | 数值产物 `products/<book>/<step>/`（`products_root()`）——**只管这一个目录**，不连带改 cache/glyph_db 等其余路径 | `<workspace>/products` |
| `GUJI_CACHE_DIR` | 派生图像缓存 列图/字块/归一图块（`cache_root()`） | `<workspace>/cache` |
| `GUJI_BATCHES_DIR` | 人裁批次登记（`batches_root()`） | `<workspace>/review/batches` |
| `GUJI_FEEDBACK_DIR` | 裁定事件日志与消费记账 `feedback/{events,consumed}/`（`feedback_root()`） | `<workspace>/feedback` |
| `GUJI_VERDICTS_DIR` | 人裁裁决表 `feedback/verdicts/<shard>/`（`verdicts_root()`） | `<workspace>/feedback/verdicts` |
| `GUJI_REPORTS_DIR` | Step9 汇总产物（`reports_root()`） | `<workspace>/reports` |
| `GUJI_RAW_ROOT` | 原图根目录，册配置的 `raw_dir` 相对它解释（`raw_root()`） | 工作区根本身（`raw_dir` 相对工作区解释） |
| `GUJI_EXCLUSIONS` | 图块排除名单（`exclusions_path()`） | `<workspace>/config/crop_exclusions.jsonl` |
| `GUJI_ALLOW_SAMPLE_DB` | 不是路径，是开关：显式声明「就用仓内小样本库」（`assert_workspace_declared()`），CLI 对应 `--allow-sample-db` | 不设=不放行，用仓内小样本库会直接报错退出 |
| `GUJI_DATASET_DIR` | 测试集仓 `open-guji-dataset` 的根（`gold.store.default_dataset_root()`）——评测口径，与本表其余「工作区下的活状态」是两回事 | `<引擎仓同级>/open-guji-dataset` |

以上除 `GUJI_ALLOW_SAMPLE_DB`／`GUJI_DATASET_DIR` 外都遵循同一条解析顺序：
**这条专属环境变量 > 工作区（`GUJI_WORKSPACE`）> 仓内默认**——专属变量只用来
「个别路径挪窝」（比如把 cache 单独指到别的盘），平时不用设，设了 `GUJI_WORKSPACE`
就够。

