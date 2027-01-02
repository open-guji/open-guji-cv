"""BookSpec：一册书的图源、页集合、dev_set 与版式常量。来自 books/<id>.yaml。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from ..errors import BadRequest
from .ref_profile import UNDECLARED, RefProfile

if TYPE_CHECKING:
    from ..utils.ink import InkSpec

#: 引擎仓内的 `books/`——**已退役**（2026-09-15 用户裁定：「以后都要读 workspace
#: 下的定义，完全不应该读 open-guji-cv 下面的」）。十册四庫的配置已全部迁进
#: `guji-workspace/<id>-<书名>/books/`。这里只留一个空目录兜底与一条报错提示：
#: 万一有人往这儿放 yaml，`load_book` 会明确告诉他放错地方了，而不是静默生效
#: ——那正是「books.yaml 有两份」那条坑的根源（工作区改了没反应，因为读的是这份）。
BOOKS_DIR = Path(__file__).resolve().parent.parent / "books"
_NUM_RE = re.compile(r"(\d+)")


@dataclass
class BookSpec:
    id: str
    title: str
    raw_dir: Path                     # 原始扫描目录
    raw_pattern: str = "{page}.png"   # 页号 → 文件名
    #: Step1 的列数先验。**现代链可以是 None**——列/行数由 `line_detect` 探出，
    #: 册配置写 `expected_cols: null`（三模式方案 §六.1）。刻本链仍是版式常量，
    #: 闸 `count_mode=exact` 拿它当硬判据；现代链走 `count_mode=detected` 不读它。
    expected_cols: int | None = 9
    #: Step3 的正文格数先验。同上，现代链是 None（由块宽 ÷ pitch 推）。
    chars_per_line: int | None = 21
    #: 按页每列字数（yaml 的 `chars_per_line_pages:`，2026-11-27，朱楓林集序页六行十四字、正文九行二十字）：
    #: `{页: 本页每列格数}`，覆盖本页的 `chars_per_line`。
    #: **一处写、各步都认**：border_detect（抬头补框）、column_geometry、column_gate、row_segment（正文与职名格网）、
    #: row_segment_gate、cut_gate 跑点名页时 `ctx.book.chars_per_line` 就是表里的数（`core/step.CPL_PAGES_STEPS`，
    #: 在注册处换、不改步代码）。各步自己显式写的 `chars_per_line`／`n_body_slots`／`expected_slots` 参数仍优先。
    #: 缺省空；空时行为与指纹逐位相同（不进 `book_deps`，写了由 `engine._self_payload` 加键 `cpl_pages`）。
    chars_per_line_pages: dict[int, int] = field(default_factory=dict)
    #: 页级开关表（yaml 的 `page_switches:`，corpus 下相对路径；2026-12-17 GUJI-792 按页定点重放，`core/page_switch.py`）：
    #: `{步: {页: {参数字段: 值}}}`，只取本册的行。没配是空表，产物与指纹逐位同旧。
    page_switches: dict[str, dict[int, dict]] = field(default_factory=dict)
    #: 版式大类（`keben`／`modern`）：选缺省管线（`core/pipeline.default_pipeline_id`），现代书的字形库分域
    #: `modern:<册>`。**不是**书 ID、也不是版本名——书 ID 是 `book_id`（字形库里记作 `meta.book_edition`），
    #: 导出用的版本名是 `book_edition`，本书用字账的键是 `params.seed_admit.edition`。
    edition: str = "keben"
    dev_set: list[int] = field(default_factory=list)
    #: 命名页集（yaml 的 `sets:`）：`{名字: [页号…]}`，用 `--pages <名字>` 选。
    #: dev_set 是切分链的分层集，历史数字都挂在它上面，**不要往里塞新页**；
    #: 要专项集（如夹注 jz）就在这里新开一个，见 vol02.yaml。
    sets: dict[str, list[int]] = field(default_factory=dict)
    #: 夹注（雙行小注）的**本书文字约定**（yaml 的 `jiazhu:`）。默认全空 = 不启用。
    #:
    #: ⚠️ **探测夹注本身不看文字**（`impl/keben/jiazhu_split` 纯几何：墨迹跨度、缝中心、
    #: 段连缀），换书照样能用。这里放的只是「这一套书的注文长什么样」这类**书级先验**：
    #:
    #: - `note_suffixes`：版本注的收尾词（《四庫全書總目》是「…採進本 / …藏本」）。
    #:   给了才启用闭集短语通道与 T1/T2 分型；不给就整册按开放文本算，不会误判。
    #: - `note_max_len`：闭集短语的长度上限（超过就当开放文本）。
    #: - `title_split`：书名与注文的分界正则（总目是「N卷 / 無卷數」）。
    #:
    #: 用户 2026-09-06 定的口径：**依赖文字可以，但必须「这套书用、下套书不用」**——
    #: 所以一律进 Book 配置，不写死在 eval / 通道代码里。
    jiazhu: dict = field(default_factory=dict)
    #: 下版框跨页先验的基准：整册「页高 − 下版框 y」的中位数（yaml 的
    #: `bottom_gap:`）。给了才启用 Step1 的下版框救援，不给则行为与加这套
    #: 机制之前逐位相同。
    #:
    #: **怎么标定**：`utils/border_geometry.measure_book_bottom_gap(整册灰度图)`
    #: 跑一次，把数写进 yaml。不在流水线里现算是因为 `border_detect` 是逐页
    #: step，现算等于每页重跑一遍全书。**不需要金标**：三册实测，整册算法
    #: 输出中位数与金标真基准只差 0~1px。
    #:
    #: ⚠️ 换书必须重新标定，别抄。三册恰好都落在 325~327px，但那是同一套
    #: 《四庫全書總目》武英殿本的版式，换一种版式没有理由仍是这个数。
    bottom_gap: float | None = None
    #: 页级字格高（period）的书级先验（yaml 的 `period_prior:`）。给了才启用
    #: 闸2 的**空栏页兜底**：栏内没有字的页推不出纵向节律，`estimate_shared_period`
    #: 必然抛错（vol01 p62/p158/p206 就是这样整页被拦的）。这类页界行是齐的、
    #: 九列切得出来，该正常产出一个"各格皆空"的页，不该算异常。
    #:
    #: **只在估不出来时兜底**，能估出来的页一律用当场估的值——所以给了这个数
    #: 也不会改变任何正常页的产物（有单测守着）。
    #:
    #: **怎么标定**：`impl/keben/row_boundaries.measure_book_period()`，或直接取整册
    #: 已有产物里正文页 period 的中位数。**不需要金标**：正文页的 period 是
    #: 书级常量，vol01 正文 108 页实测 115.0±1.67px、vol02 186 页 113.0±2.37px。
    #:
    #: ⚠️ 别拿全书页混着算——职名/目录页的字距本来就不同（vol01 roster 中位
    #: 70、std 15.6），混进来会把中位数拉偏。只用 page_type == body 的页。
    #: 换书必须重新标定。
    period_prior: float | None = None
    #: 页表钉版（yaml 的 `source_rev:`）：`guji source pull` 与跑批 prep 按它取 R2 页表的这一版。
    #: 不写 = 取最新的正式版（status=final；`staged` 预发版只按钉取）。换图源时先发预发版，
    #: 再在册 yaml 里同时改 `source_rev` 与 `raw_dir`，一次推库就切过去（doc/design/殿本换图源-siku-qiefen-v2.md §三）。
    source_rev: int | None = None
    #: 这册书有哪些页。空 = 扫 `raw_dir` 目录。yaml 里可写整数，也可写区间
    #: 字符串 `pages: ["10-380"]`（见 `_expand_pages`）——一卷书里装了多种著作时，
    #: 几本册配置共用同一批原图、各自用 `pages:` 划范围，不必复制图像。
    pages: list[int] = field(default_factory=list)
    # Step0 预清理：{页号: [规则, ...]}。默认空 = 不做任何处理。
    # 只对手工登记过的页生效，不改磁盘原图，见 utils/preclean.py。
    preclean: dict[int, list[dict]] = field(default_factory=dict)
    #: 显式指定这册走哪条管线（yaml 的 `pipeline:`）。**旧写法**：2026-11-28 起只有一条默认链 `guji_default`，
    #: 写旧链 id（keben_body_v2／keben_free／modern_body）等于写对应的 `layout:`（`core/seg_set.LEGACY_PIPELINES`）。
    pipeline: str | None = None
    #: 版式（yaml 的 `layout:`，2026-11-28 三链合一）：grid 有格网刻本写本／free 坊刻自由版式／print 现代排印。
    #: 只决定默认链 1b–2b 放哪几步，不进指纹。不写按 seg_set、书仓 base、edition 推（`core/seg_set.layout_of`），缺省 grid。
    layout: str | None = None
    #: 切分代码归哪一套书（yaml 的 `seg_set:`，`core/seg_set.py` 登记）。不写 = 按管线推。
    seg_set: str | None = None
    #: 切分共用实现（yaml 的 `seg_impl:`，2026-11-29；如文渊阁写本组写 `wenben`）：`impl/<名>/` 里的模块覆盖缺省实现同名模块，
    #: 书仓 `code/` 的覆盖仍优先（`core/seg_set.IMPL_OVERLAYS`、`resolve`）。不写 = 与加这个字段之前相同。可以写在组配置里。
    seg_impl: str | None = None
    #: 人标的版面提示（yaml 的 `layout_hints:`，自由版式管线用）：哪页不切、分几块、每块几列。
    #: 存 yaml 原样（键转成字符串），读配置时用 `utils/layout_hints.parse_layout_hints` 校验形状。
    layout_hints: dict = field(default_factory=dict)
    #: 各层原样的 `page_layout`（低 → 高，[(层名, 原文)]；`core/page_layout.py`，2027-01-02）。能编译成旧字段的已编进
    #: params／layout_hints 等；这里留给读新参数（fmt、note、marks、tiers…）的步用 `page_layout_at(页)` 取。不写 = 空。
    page_layout_layers: tuple = ()
    #: 改写成 page_layout 时记的旧口径参数哈希（yaml `legacy_params_hash: {步: [改写后, 改写前]}`，`guji-cv book migrate` 写）：
    #: 只给 12-22 前的旧产物认新鲜用（`Engine.legacy_fingerprint`）；产物都跑过一遍（就地改写成新口径）后可以删。
    legacy_params_hash: dict = field(default_factory=dict)
    #: 页型表（yaml 的 `page_kinds:`，2026-11-04）：`{body|table|roster: [页号…]}`，一张表说清哪些页是什么页。
    #: 读配置时翻成 `params` 里原有的三个 Step 参数（`core/page_kinds.py`），值不变、指纹不变；老写法照旧能用。
    page_kinds: dict = field(default_factory=dict)
    #: 性质驱动切分配置（yaml 的 `seg_properties:`，2026-12-26，`core/seg_properties.py`）：
    #: 6 项正交书级属性（edition / edition_tier / rhythm / frame_layers / ink_source / has_raised_head / headed_frame）。
    #: 空字典（缺省）＝不启用，指纹与行为逐位不变；非空时展开为基线层，严格垫在显式 `params` 之下。
    seg_properties: dict = field(default_factory=dict)
    notes: str = ""
    #: 已删：Step5-c `ocr_candidates` 与 Step6b `group_decide` 两步连同书级开关
    #: `ocr_candidates:` / `group_decide:`（2026-10-18，sheldon 定）。老 yaml 里还写着
    #: 这两个键的照常能读，只是不再有任何作用。
    #: Step7 铁证放行通道（yaml 的 `iron_gate:`）。**默认关闭**——D 道影子验收
    #: 2026-09-25～27 全书实测（bxgb、vol03，`open_guji_cv.clustering.iron_evidence`）
    #: 对人裁核对累计 348 格 0 错，2026-09-27 用户批准转正、按书开（先只给测过的
    #: 两本书开），见 overview 项目进展/图片初步数字化/进度/Step7-放行判定/
    #: 任务书-D-铁证放行影子验收.md。**只放行文本，不进字形库**（不写 admissions）——
    #: 这是用户批复时特意加的口子，避免「自己放行的字变成下次放行的证据」自我强化；
    #: 回退只需把这个开关改回 false 重跑 `seed_admit`，不用撤库。
    iron_gate: bool = True   # 2026-10-23 sheldon 定缺省开（20 册全开）
    #: Step9-9.3 对勘的**证人**（整理本）清单（yaml 的 `references:`）。
    #: 每项 `{file, label, form, punct, script, accuracy, accuracy_evidence}`（四维见 `core/ref_profile.py`；
    #: 旧键 `quality`／`line_is_column` 2026-11-28 起不再读）。
    #: 空 = 退回单证人（与 `align_ref` 同一份默认语料）。
    #:
    #: `accuracy` 定证人排序与多证人不一致时的**加权**，也定 seed_admit 的参校本信任档。
    #: `form: column` 标记「这份证人的一行 ＝ 我们刻本的一列」：四库光盘版
    #: 实测如此（vol01 列首命中行首 94.7%、命中者列长相等 87.2%），据此可以做
    #: **独立于字符对齐**的丢格检测，见 `report/witness.py::col_verdict`。
    references: list[dict] = field(default_factory=list)
    #: 参校本属性（yaml 的 `reference_profile:`，2026-11-08，`core/ref_profile.py`）：按页段写 `kind: column|text|none`，
    #: 段用 `ref:` 指 `references[]` 里哪一份（准确度看那一份的 `accuracy`，段上可压低）。未声明 = 每页 `column`、`declared=False`，
    #: 各步行为与加这个字段之前逐位相同。**不进任何 Step 的 `book_deps`**（会让所有册指纹变），要进指纹用 `page_token`。
    reference_profile: RefProfile = field(default_factory=lambda: UNDECLARED)
    #: 书级 5b 字表（yaml 的 `rare_charset:`，2026-11-08）：Step5-b 候选字表用的语料文件（同 `references[].file` 的写法），
    #: 与参校本脱钩，无参照的书／页也有字表。None = 照旧取 `references[0].file`（`align_ref.book_corpus`）。
    #: 只定键名与读取，Step5-b 接线是参校本属性 C 块；同样不进 `book_deps`。
    rare_charset: str | None = None
    #: ── 三模式（古籍 / 现代竖排 / 现代横排）的版式属性（2026-09-14 加，见 overview
    #: `图片初步数字化/进度/总览/05-三模式管线方案.md` §二、§六）。旧册 yaml 不写就是
    #: 默认值，行为与加这些字段之前逐位相同。
    #:
    #: `writing_mode`：`vertical-rl`（竖排，默认）| `horizontal-tb`（横排——页面在
    #: 原图入口顺时针旋转 90° 后按竖排处理，见方案 §三）。
    #:
    #: 2026-09-15：**旋转已实现**（`core/step.py::RunContext.raw_page`），算法链
    #: 跑得动；但 `core/anchor.py` 的 `to_original()` 还没有，所以产物坐标是
    #: 读序空间、控制台叠图看着是横躺的。面向人的三处（叠图/金标/Step9 导出）
    #: 要等那一半补上，见方案 §三与 §九.10。
    writing_mode: str = "vertical-rl"
    #: `frame`：`ruled`（有版框界行，Step1 走 `border_detect`，默认）|
    #: `none`（无版框，Step1 走 `line_detect`）。管线 yaml 决定实际跑哪个 Step，
    #: 这个字段只用来选默认管线与给控制台看。
    frame: str = "ruled"
    #: `script`：`trad`（繁体，默认）| `simp`（简体）——字表/语料/OCR 字典按它选。
    script: str = "trad"
    #: 字距（沿列方向的字身 pitch）像素先验；现代模式 Step3 `runs` 切分估不出
    #: 字身大小时兜底。同 `period_prior` 只在估不出来时用。
    pitch_prior: float | None = None
    #: Step0 分页（yaml 的 `page_split:`）：一张扫描页含多页原书时（上下两栏拼一页、
    #: 对开等），先裁成逻辑页再进管线。见 `utils/page_split.py`。空 = 不分页。
    page_split: dict = field(default_factory=dict)
    #: 上 / 下版框的**搜索带占页高的比例**（yaml 的 `top_band_frac` /
    #: `bottom_band_frac`）。不写 = 用 `find_horizontal_border` 的默认 0.15。
    #:
    #: ⚠️ **天头（或地脚）比页高的 15% 还宽的书必须调大**，否则真版框根本不在
    #: 搜索窗口里。探测器**不会报错**——它只是在天头空白里挑一个峰，给出偏上
    #: 几百 px 的 `top`，下游列窗整体上移、列图切歪，最后表现成闸2 大批列
    #: `side_floor` 超标（看着像「界行没剥干净」，其实是窗口压根没对）。
    #:
    #: **怎么标定**：量整册「版框上沿 y / 页高」的最大值，再留一截余量。
    #: 北行日錄刻本（筒子页，天头 ≈585px / 页高 2343px = 25%）实测：0.15 时
    #: 54/54 页全部落空、误差中位 440px；0.26 起误差中位 12px，且一直到 0.40
    #: 结果逐页不变——**不是卡在临界值上**，所以取 0.30 留足余量。
    #: 换书要重标；一页一个半叶的书天头窄，默认 0.15 就够。
    top_band_frac: float | None = None
    bottom_band_frac: float | None = None
    #: `leaf_layout`：`single`（一页 = 一个半叶，默认）| `folio`（**筒子页**：一页 =
    #: 一整版 = 两个半叶，中间夹版心/书口）。
    #:
    #: 筒子页**不必先分页**（beixing-guben 实测：Step2 一行没改就跑通）——
    #: `page_column_windows` 把列定义成相邻两条 `verticals` 之间，版心两侧的书口栏线
    #: 在它眼里就是普通界行；上下版框虽名义上左右半叶各一条，实测两半几乎共线
    #: （版心处 y 差 0.1~8.9px，远小于 `column_bounds` 已在处理的 14.5px 锚点漂移），
    #: 一条 `HLine` 够用。
    #:
    #: 代价是**版心占掉一个列位**：`expected_cols` 要按整版填（北行日錄刻本：
    #: 9 + 版心 + 9 = **19**，版心是第 10 列；版心宽 117px vs 正文 119px，只窄 2px，
    #: **不能**靠宽度认它，只能靠位置），且下游必须把版心那一列排除在正文之外——
    #: 这就是 `border_detect` 产 `line_index` 把它标成 `margin` 的原因。
    #: ⚠️ 这个数曾被写成 20（多算了页边那条假线），Step1 因此每页被迫多收一条线。
    leaf_layout: str = "single"
    #: `norm_stroke`（yaml 同名）：字形归一时**两边都骨架化再统一细化到 N px**
    #: （`normalize.stroke_normalize`）。None = 不做（缺省，四庫總目那批就是）。
    #:
    #: **这是册级属性，不是链级**——它取决于「这本书的笔宽 vs 字体模板的笔宽」
    #: 差多少，所以放在册配置里，不写进 `keben_body_v2.yaml`（那会把四庫總目
    #: 一起改掉）。北行日錄刻本实测（都归一到 64×64 之后）：
    #: 书块笔宽 p50 **4.65px**、I.Ming 模板 **3.82px**，差近 1px，`cov` 会把
    #: 「粗细差」当成「形状差」——不归一时 字→宇、旦→且、宣→宜/直 每个实例都反，
    #: 字/旦/宣 一个都进不了库（seed_witness 2026-09-15 实锤）。
    #:
    #: ⚠️ **播种与 Step5-a 必须用同一个值**，否则库被一把尺子筛、又被另一把尺子查，
    #: 等于白播。`seed-witness --norm-stroke` 与 `glyph_match` 都读这个字段。
    #:
    #: ⚠️ 它**不是免费的**：`stroke_normalize` 的 docstring 记着 2026-08-24 撤掉它的
    #: 理由——膨胀到 3px 会把 已/巳、日/曰 这类开口糊死。所以只在「书与模板笔宽
    #: 确实差得多」的册上开，别当默认值抄。
    norm_stroke: int | None = None
    #: `frame_bar_strategy`（yaml 同名）：Step4 认「版框横条」用哪套判据。
    #: 取值见 `clustering/frame_bar_strategy.py`：
    #:
    #: - `side_gap`（缺省，历史行为）：靠「横条填满文字带两侧空档」。
    #:   前提是**字的横笔不满宽**，对「巨/雲/二/亘」这类上下横横贯全字宽的字
    #:   不成立——bxgb p4 实测「巨」上横行墨 0.60 > 阈值 0.55，整条上横被抹掉，
    #:   人裁时表现成「最上一横不见了」。
    #: - `border_line`：用 Step1 拟合的**整页版框直线**定位，只抹贴线且够厚的段。
    #:   bxgb 全书 400 列图实测：厚≥6 且在端区 61 段（真框，抹）、厚<6 在端区
    #:   57 段（字横，放过——正是老判据误抹的那批）、厚≥6 在中部 0 段（无误伤）。
    #: - `off`：不抹（没有版框的现代排印本）。
    #:
    #: ⚠️ **版框被抬头突破、或版框模糊的册不能用 `border_line`**：四庫總目正是
    #: 这两条都占（抬头字越过版框线，位置判据会把抬头笔画当框），所以缺省保持
    #: `side_gap`，只在确认过版框清晰且不被突破的册上开。
    frame_bar_strategy: str = "side_gap"
    #: `binarized_input`（yaml 同名）：Step1 起的**几何链路读整页二值副本**，
    #: 而不是灰度原图（`utils/binarized.binarize_page`，Sauvola 31/k=0.10）。
    #:
    #: ⚠️ 2026-09-17 补：最初猜的理由——「界行是浅灰细线，固定阈 `<128` 砍掉
    #: 一半，局部阈能留住，这是北行日錄刻本要上 `column_grid` 的根子」——
    #: **实测不成立**。同一把窗形判据（线位是否有高出两翼的窄峰；墨占比判据
    #: 是反的，见 `feedback_vline_verify_by_overlay`）逐页量：灰度 58.6%、
    #: 二值 58.6%，**逐位相同**。二值没有把界行信号找回来，全书仍约 43% 的
    #: 线是 `column_grid` 插值撑出来的，跟灰度时期一样。
    #:
    #: 真正验证成立、值得留着的理由只有一条：**线距均匀度**。bxgb 全书 54 页
    #: 实测，二值比灰度更匀的 10 页、更差 4 页、持平 13——这和「界行找回来」
    #: 是两件事，具体机理未查（大概是 Sauvola 局部阈让个别列竖线定位抖动更小）。
    #:
    #: ⚠️ 缺省 `False`，**只在逐册验过之后开**：`ink_threshold`、`side_floor`
    #: 0.045、`GRID_MIN_SCORE` 20 那一堆几何常数是在灰度上一起标定的
    #: （见 `utils/binarized` 模块 docstring 的警告）。bxgb 上实测这些阈值几乎
    #: 都不用动（`side_floor` 比值 1.000、`FRAME_ROW_T=0.5` 仍分得开框与正文），
    #: 但这是**这一册**的结论，不能推广到四庫那种版框模糊的册。
    binarized_input: bool = False
    #: `faint_binarize`（yaml 同名，2026-12-24 CV1，CV0／CV2 定）：**点名页号**的淡印灰度页读图时转黑白（灰度 < `faint_binarize_thr` 记墨，
    #: 见 `utils/faint_ink.py`）：`faint_binarize: [4, 5, 9, …]`。缺省空＝关、不进指纹，别的页与别的书逐字节不变；全上古文 023 有 29 页淡印图（字被判空）。
    #: 只换读进来的图，页图文件不动。写了 `ink` 的册不起作用。
    faint_binarize: tuple = ()
    faint_binarize_thr: int = 185
    #: `ink`（yaml 同名，2026-11-17 用户定）：册级墨层＋二值化（`utils/ink.InkSpec`）。写了就由它决定
    #: Step1 起读的页：彩图先转墨色（压朱印朱批），再二值（缺省 Otsu＋去小斑）。**None＝没写＝老行为**
    #: （灰度；`binarized_input` 照旧），指纹逐位不变。写了它 `binarized_input` 不再起作用。见 `utils/ink.py`。
    ink: "InkSpec | None" = None
    #: `column_grid`（yaml 同名）：Step1 竖线走**网格模式**——版框定死、列距均匀、
    #: 逐槽验线、探不到的槽位按几何插值（`peak_line_search.find_vertical_lines_grid`）。
    #: 给**界行没印全**的书用：北行日錄刻本 972 个槽位里 120 个（12.3%）没有线，
    #: 自由模式在这些槽只能拿字身假峰凑数。前提是 `expected_cols` 是真值。
    #: 默认 False = 自由模式，四庫總目那批不受影响。
    column_grid: bool = False
    #: `col_pitch`（yaml 同名）：**列距**（相邻界行间距，含界行本身）像素先验，
    #: 网格模式用它过滤版框对。量法：版框宽 / 列数，逐页取中位。北行日錄刻本 119。
    #: ⚠️ 与 `pitch_prior` 不是一回事——那个是沿列方向的**字距**，给现代链 Step3 用。
    col_pitch: float | None = None
    #: `columns`（yaml 同名，2026-11-03）：列宽均匀约束（`seg/columns.ColumnSpec`）。各书在 `book_defaults.yaml` 写，
    #: 册 yaml 可覆盖：`columns: {uniform: strict|loose|off, inner_band: [0.9, 1.1], outer_band: [0.85, 1.3], pitch: null}`。
    #: 不写＝strict＋殿本实测带（与 1.x 列距救援缺省开同义）。设计见 doc/design/列宽均匀约束.md。
    columns: dict = field(default_factory=dict)
    #: `frame_height`（yaml 同名）：**框高**（下版框 y − 上版框 y）像素中位，册级统计。
    #: 网格模式用它把 `GRID_MIN_SCORE` 换算到本书的尺度——半高宽匹配分 =
    #: 沿线投影行数 / 半高宽，**跟框高成正比**，在 2801×2343 / 框高 1482 上标的
    #: 那个 20.0 换一本分辨率差一倍的书直接失效。
    #:
    #: ⚠️ **不给不报错，只静默退化**：偏小 → 真界行被拒、整页插值；偏大 → 字身假峰
    #: 混进来。跟 `top_band_frac` 同型的坑。给了才换算，不给就用北行日錄那组绝对值。
    #:
    #: **怎么标定**：`peak_line_search.measure_book_frame_height(整册 mask)` 跑一次
    #: 写进 yaml。跟 `bottom_gap` 一样不在流水线里现算——`border_detect` 是逐页 step，
    #: 现算等于每页重跑全书。⚠️ 换书必须重标，别抄。
    frame_height: float | None = None
    #: 上/下外框相对「竖直外框内外间距」的偏移（yaml 的 `outer_shift: {top: , bottom: }`）。
    #: 版框四边不等距，先验是从竖直外框量的，套到上下要先减掉这个差，否则搜索窗口偏外。
    #: **这个差是按书变的**：vol01 量出 top -4.2 / bottom -6.3，vol02 实测 **top -12.0 /
    #: bottom -19.8**（n=136/110，std 7.9/6.5）——差了 8~13px，正好把 3~5px 厚的薄外框
    #: 挤出窗口，整册漏报几十页。不给就退回 `border_geometry.OUTER_PRIOR_SHIFT` 的缺省值。
    #:
    #: **怎么标定**：`utils/border_geometry.measure_book_outer_shift(整册)` 跑一次写进
    #: yaml。⚠️ 换书必须重标，别抄。
    outer_shift: dict = field(default_factory=dict)
    #: 上/下外框离内框线多远的**书级中位**（yaml 的 `outer_gap: {top: , bottom: }`）。
    #: 给了才启用「探不到就按册基准兜底」（见 `border_geometry.OUTER_INK_FALLBACK`）：
    #: 整册这个量极稳（vol02 上 38.6±8.3 / 下 27.2±5.3），某页磨损糊了探不到时按基准
    #: 邻域找弱一档的墨，比报 None 强。估出来的会标 `*_outer_estimated=True`。
    #: **怎么标定**：`utils/border_geometry.measure_book_outer_gap(整册结果)`。换书重标。
    outer_gap: dict = field(default_factory=dict)
    #: 版框**本来**有几层（yaml 的 `frame_layers: {top: 2, bottom: 2}`）。
    #: 一本书的版式是一致的：雙邊框的书每一页上下都是内+外两条，个别页印不清、
    #: 被污糊住、或磨没了，**不代表这一页的版式变了**——只代表这一页没看清。
    #:
    #: 不声明（空 dict）时按老行为：逐页猜 `frame_kind`，探不到就 `none`。
    #: 声明 `2` 的边改成「外框一定存在，只是位置要猜」：
    #:   - 不再判 `single`（四庫總目实测：判 single 的粗条中位 26px，而真内框线
    #:     只有 0~8px——那是内外框之间的空隙被污糊连成了一片，不是單邊框）；
    #:   - 探不到就按 `outer_gap` 册基准落位，标 `*_outer_estimated=True`。
    #: 声明 `1` 的边则相反：只有一条，不找第二条。
    #:
    #: **怎么定**：看整册 `frame_kind` 分布——上边框 90% 判 double 说明版式就是 2 层。
    #: ⚠️ 只管上下；左右 Step1 只探内框，外框不关心（2026-09-22 用户确认）。
    frame_layers: dict = field(default_factory=dict)
    #: 只给版面 `border_detect` 判框型用的声明（yaml 的 `frame_declared: {top: 2, bottom: 2}`，2026-11-29，CV1）。
    #: 写了它，`border_detect` 用它代替 `frame_layers` 判上下框型（2＝外框一定存在、探不到按 `outer_gap` 估）；
    #: 切字的 `column_warp`／`column_end`／`column.py` 仍只读 `frame_layers`，不会因此多剥一道线
    #: （史記 11-24：写 `frame_layers.top: 2` 会让列上框下移约 24px、首字横笔被切，框型声明和剥线要拆开）。
    #: 不写（空 dict）＝老行为，指纹逐位不变（同 `side_frame`，不进 `book_deps`）。
    frame_declared: dict = field(default_factory=dict)
    #: 左右外框在哪一侧（yaml 的 `side_frame: {even: left, odd: right}`，2026-11-23）。键是页码奇偶，
    #: 值是**纸边侧**（有外框的那一侧；远离版心）——靠版心一侧没有外框。声明了就只在那一侧量外框，
    #: 量不到按 `outer_gap.side` 估；不声明＝老行为（两侧比强弱）。值 `none` 表示这一类页左右都不找（如封面类整册规律不适用时）。
    #: **怎么定**：看整册金标／产物里 `v_outer_side` 与页码奇偶的对应；换书必须重标，别抄（殿本偶左奇右，史記相反）。
    side_frame: dict = field(default_factory=dict)
    #: `vline_polyline`（yaml 同名，默认 True）：Step1 界行要不要按弯度做三段折线拟合。
    #: **界行淡而断的书要关**：折线的判弯量 w80 在那种书上量的是"线有多断"，平直页
    #: 也被判成弯页，折点在淡线上找不到墨就整页齐刷刷平移几十 px（北行日錄刻本
    #: p40/p41 实测 33~39px，闸2 只剩 1/19 列）。关了只量 w80 不拟合，整页直线。
    #: 四庫總目那批界行实黑、w80 3~6，默认 True 行为不变。
    vline_polyline: bool = True
    #: 字体判定结果（yaml 的 `font:`，`calibrate font` 写回；**尚未实现**）。
    font: dict = field(default_factory=dict)
    #: 书级码位配置（yaml 的 `codepoints:`，字形库 11 §〇，2026-09-27 加）。2026-10-24 起先取工作区级
    #: `config/codepoints.yaml`（与 `books/` 同级，同一字形库的各册共用），册 yaml 里写的逐条覆盖（`_ws_codepoints`）。
    #: 逐条优先级（低 → 高）：组配置的 `codepoints:`（几部书共用，12-09 起）< `config/codepoints.yaml` < 基础配置 `book_defaults.yaml` 的 `codepoints:` < 册 yaml < 运行覆盖。
    #: 书级码位只写一处：放 `config/codepoints.yaml`（它是这套书字形库的归一表），基础配置里别再写 `codepoints:`。
    #: `{另一码位: 本书指定码位}`——如 `{别: 別}` 表示这本书里「别」这个码位一律
    #: 按「別」统一（库、人裁、用字账都算作「別」，评测认它们是同一字、不算错）。
    #:
    #: **只管「两形人几乎分不出、一本书该统一用一个码位」这一类**（别/別、内/內）；
    #: 「刻的形状真能分开」那一类（强/強、却/卻、回/囘、并/幷）逐例照录，不进这张表，
    #: 进 `config/confusable_human.json` 的形近对表。两类的区分见字形库 11 §〇。
    #:
    #: 空 = 不启用，行为与加这个字段之前完全一样。**选哪个码位是统计出来的**：
    #: 该书库＋人裁里两码位各多少，取与整理本一致的那个（见 `scripts/glyph_codepoint_census.py`
    #: 与 `scripts/glyph_codepoint_unify.py`），不是猜的。
    codepoints: dict[str, str] = field(default_factory=dict)
    #: Step6 词典+AI 证据文件（yaml 的 `step6_ai:`，2026-09-27 加，D-Step6）。
    #: 异步外包段产出的逐格 JSONL（`{key, groups, ai}`，schema = `DecisionRec.groups` /
    #: `AiEvidence`），相对路径锚工作区根。`context_decide` 读它挂到对应字位的
    #: `DecisionRec.groups/ai` 上，**只进产物、不改放行**（`seed_admit` 不读 `ai`）。
    #: 空 = 不启用，参数指纹与产物逐字节同加这个字段之前（见 `ContextDecideParams`）。
    step6_ai: str = ""
    #: 书级 Step 参数覆盖（yaml 的 `params:` 段，2026-09-27，D-书级admit覆盖）。
    #: 形状与 `Pipeline.params` 完全一样——`{step_id: {字段: 值}}`，**取名也一样叫
    #: `params:` 而不是 `admit:`**：任务书要解决的不只是 `seed_admit` 一个步骤
    #: （`context_verdicts` 是，未来别的步骤书级微调大概率也是），叫 `admit:`
    #: 会把「书级参数覆盖」这个通用机制窄化成「只服务放行」，下次要给别的步骤
    #: 加书级参数又要新开一个顶层字段。跟管线 yaml 用同一个名字、同一种形状，
    #: 也省得两处各记一套写法。
    #:
    #: **优先级**：Step 默认 < 管线 yaml `params:`（`Pipeline.params`） < 套书缺省 `books/<套书>/defaults.yaml` <
    #: **这里**（基础配置 ∪ 册 yaml ∪ `--override`） < 调用方覆盖（CLI `--params` / 控制台表单）——
    #: 合并逻辑在 `core/engine.py::Engine.__init__`，跟在管线层之后、调用方覆盖之前按字段叠一层
    #: （2026-11-03 起在字典层面叠；以前管线 yaml 写过的字段册配置盖不住）。
    #: 空 = 不启用，指纹与产物逐字节同加这个字段之前（合并时空字典不改变任何
    #: 已有 Step 的参数取值）。
    params: dict[str, dict] = field(default_factory=dict)
    #: 本册固定的 cv 版本（yaml 的 `cv_version: "0.3.0"`，不带 `v`；设计 §2a 第 1 条）。
    #: 只做护栏用：`guji step`／`pipeline` 发现装的版本不同就拒跑（`core/cv_version.py`，
    #: GUJI-577）。不进任何 Step 的 `book_deps`，不进指纹；None = 没固定，不设防。
    cv_version: str | None = None
    #: 本册钉住的语料库版本（yaml 的 `corpus: 1` 或 `v1`；设计见 doc/design/语料库版本化方案.md）。
    #: 钉了之后，语料类内容指纹（`core/corpus_pin.PIN_FIELDS`）在 `params_for` 里换成 `corpus-vN`，
    #: 指纹只认版本号；不写 = 照旧按内容哈希，行为与加这个字段之前逐位相同。
    corpus: int | None = None
    #: yaml 的 `corpus_dev: true`：这个总号的语料还在开发，跳过清单校验（指纹照样带 `corpus-vN`）。
    #: 发版时 `guji corpus release` 校验后去掉；带着它的册配置不许推中心库。不进 `book_deps`。
    corpus_dev: bool = False
    #: 本册钉住的字形库号（yaml 的 `glyph_pin: 1` 或 `g1`；见 `core/glyph_pin.py`）。钉了之后
    #: seed_admit 的人裁、近似字指纹在 `params_for` 里换成 `glyph-gN`，别处人裁进库不让本册过期；
    #: 不写 = 照旧按库内容哈希，行为与加这个字段之前逐位相同。
    glyph_pin: int | None = None
    #: 本册钉住的 PUA 码表共享层版本（yaml 的 `pua_table_pin: 1` 或 `v1`；中心库 `pua-wyg`，见 `core/pua_table_pin.py`）。
    #: 钉了之后 seed_admit 的码表（`pua_code_table`）读共享层这一版、码表内容指纹进参数；不写 = 读本书 `config/pua/pua_table.jsonl`，
    #: 行为与加这个字段之前逐位相同。
    pua_table_pin: int | None = None
    #: 本册钉住的模型总号（yaml 的 `model: 1` 或 `m1`；见 `core/model_pack.py`）。钉了之后读模型的步
    #: 起跑前校验清单；同时钉了 `corpus:` 的册，`group_flow_fingerprint` 并上模型内容（补缺口）。
    #: 不写 = 行为与加这个字段之前逐位相同。
    model: int | None = None
    #: 本册钉住的书级代码版本（yaml 的 `code: 3` 或 `k3`；书仓 `code/`，见 `core/book_code.py`，2026-11-09）。
    #: 钉了之后起跑前拿工作副本比 `code/releases/k<N>.json`，不符拒跑。不进指纹（指纹按代码内容算）；
    #: 不写 = 用工作副本，行为与加这个字段之前相同。
    code: int | None = None
    #: 冻结基线（yaml 的 `freeze:`；ai-team `domain/CV/规范/冻结基线与重跑分级.md`，GUJI-601）。
    #: 到 0.1.0／1.0.0 的册登记：`{at: "0.1.0", cv_version: "0.2.0", snapshot: <ws 里快照分支>}`
    #: 或 `manifest: <快照 manifest.json 路径，相对工作区>`。登记后 `close-check` 1a 改比快照
    #: 产物 sha，不再因 cv 升版、人裁进库报过期。不进 `book_deps`、不进指纹；空 = 草稿册。
    freeze: dict = field(default_factory=dict)
    #: 缺页（yaml 的 `gaps:`，2026-11-18 用户定）：**只按图片页号记**，不另立书上页号。一段连续缺的写一条：
    #: `after_page`（缺在这张图之后）、`what`（照书上说缺了什么，如「卷九叶九、叶十」）、
    #: `kind`（`原书缺`＝藏本本身没有 / `未拍`＝书里有、图没拍到）、`est_chars`（估计缺多少字，可缺）、
    #: `evidence`（怎么定的、谁、哪天，可缺）。图片页号、产物、人裁、字位 id 一概不动；
    #: 不进任何 Step 的指纹（没有 Step 读它），只给导出（`NNN.gaps.json`）、对勘报告和网站用。
    gaps: list[dict] = field(default_factory=list)

    def canonical_char(self, ch: str) -> str:
        """`ch` 是本书 `codepoints` 配置里「该统一掉的那个码位」时，返回本书指定的
        目标码位；否则原样返回（含 `ch` 本来就是目标码位、或这对字根本没配置两种情况）。
        没配置 `codepoints` 时对任何字都是恒等函数，行为与加这个字段之前一样。"""
        return self.codepoints.get(ch, ch)

    def codepoint_equal(self, a: str, b: str) -> bool:
        """`a`、`b` 按本书书级码位配置算不算「同一个字」——给 D 的评测、R 的候选用：
        两形按 `codepoints` 统一到同一目标码位后相等，就不算异字（不算错、不算两个候选）。"""
        return self.canonical_char(a) == self.canonical_char(b)

    # ── 页 ───────────────────────────────────────────────────────────
    def page_layout_at(self, page: int):
        """这一页 page_layout 叠好的参数（`page_layout.Resolved`）；册没写 page_layout → None。
        步里读了哪几项，就在 `StepSpec.page_layout_keys` 声明（进按页指纹）。"""
        if not self.page_layout_layers:
            return None
        from .page_layout import load_spec, resolve_page
        sp = self.__dict__.get("_pl_spec")
        if sp is None:
            sp = load_spec([(n, r) for n, r in self.page_layout_layers])
            self.__dict__["_pl_spec"] = sp
        return resolve_page(sp, int(page))

    def raw_path(self, page: int) -> Path:
        return self.raw_dir / self.raw_pattern.format(page=page)

    def all_pages(self) -> list[int]:
        if self.pages:
            return list(self.pages)
        if not self.raw_dir.exists():
            return []
        suffix = Path(self.raw_pattern).suffix
        found = []
        for p in self.raw_dir.iterdir():
            if p.suffix.lower() != suffix.lower():
                continue
            m = _NUM_RE.search(p.stem)
            if m and self.raw_pattern.format(page=int(m.group(1))) == p.name:
                found.append(int(m.group(1)))
        return sorted(found)

    def resolve_pages(self, selector: str | list[int] | None) -> list[int]:
        """'dev_set' / 'all' / 命名集 / '3-6,9' / [3, 4] → 页号列表（升序去重）。

        命名集来自 yaml 的 `sets:`（如 vol02 的 `jz`）。名字优先于页号表达式，
        但 `dev_set` / `all` 是保留名。
        """
        if selector is None or selector == "dev_set":
            return list(self.dev_set) or self.all_pages()
        if selector == "all":
            return self.all_pages()
        if isinstance(selector, list):
            return sorted(set(int(p) for p in selector))
        if isinstance(selector, str) and selector in self.sets:
            return sorted(set(int(p) for p in self.sets[selector]))
        # 中文输入法下全角逗号/连字符/空格极常见（控制台页码框实测踩到：
        # 输入 "161，51" 直接 500）。切分前统一归一化，顺带把空格也当分隔符。
        expr = (str(selector).replace("，", ",").replace("、", ",")
                .replace("－", "-").replace("—", "-").replace("~", "-")
                .replace("　", " "))
        expr = ",".join(expr.split())          # 空格分隔也认
        pages: set[int] = set()
        for part in expr.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                a, b = part.split("-", 1)
                pages.update(range(int(a), int(b) + 1))
            else:
                pages.add(int(part))
        return sorted(pages)

    def resolve_pages_ext(self, pages: str | list[int] | None) -> list[int]:
        """`resolve_pages` 的公共外壳：多认 `list:<清单名>` / `cells:<页:列:格,...>`
        两种前缀（人裁清单与坐标点名的约定，来自 `review/cards.py::parse_cells_spec`
        与 `feedback_root()/lists/*.txt`），两者都点的是具体字位/列，不是页码
        表达式，落到原 `resolve_pages` 会对 `int("list:...")`／`int("cells:...")`
        抛 `ValueError`（issue #154：C #67 查出的 `core/book.py:369` 这处，在
        `column_review`/`slot_count_review`/`step9`/`glyph_match`/`products`/
        `runs` 六个 router 的八处调用里都能复现）。

        除 `list:`/`cells:` 外，其余写法原样交给 `resolve_pages`。**不认识的
        写法（含两种前缀自己的错，如清单不存在/为空、`cells:` 坐标写错）一律
        收口成 `BadRequest`**，不让 `ValueError` 冒泡成控制台的裸 500——
        `BadRequest` 是 `errors.py` 的领域异常，配 `console/errors.py` 的
        `@maps_http` 用就是 400；没挂 `@maps_http` 的调用方（如 `runs.py`）
        自己 `except BadRequest` 转 `HTTPException(400, ...)`。
        """
        if isinstance(pages, str):
            if pages.startswith("cells:"):
                try:
                    ids = parse_cells_spec(pages, self.id)
                except ValueError as e:
                    raise BadRequest(str(e)) from e
                return sorted({int(i.split(":")[1]) for i in ids})
            if pages.startswith("list:"):
                from .workspace import feedback_root
                lp = feedback_root() / "lists" / f"{pages[5:].strip()}.txt"
                if not lp.exists():
                    raise BadRequest(f"清单不存在：{lp}")
                ids = {ln.split("#", 1)[0].strip()
                       for ln in lp.read_text(encoding="utf-8").splitlines()
                       if ln.strip() and not ln.lstrip().startswith("#")}
                pgs = {int(i.split(":")[1]) for i in ids if i.count(":") >= 3}
                if not pgs:
                    raise BadRequest(f"清单是空的或没有可用坐标：{lp}")
                return sorted(pgs)
        try:
            return self.resolve_pages(pages)
        except ValueError as e:
            raise BadRequest(f"页号表达式错误：{e}") from e

    def chars_per_line_at(self, page: int | None) -> int | None:
        """本页每列格数：`chars_per_line_pages` 点名的页取表里的数，其余取册级 `chars_per_line`。"""
        if page is not None and self.chars_per_line_pages:
            v = self.chars_per_line_pages.get(int(page))
            if v:
                return int(v)
        return self.chars_per_line

    def __post_init__(self) -> None:
        if self.seg_properties:
            from .seg_properties import load_seg_properties, merge_into_params
            self.seg_properties = load_seg_properties(self.seg_properties)
            if self.seg_properties:
                rs = (self.params or {}).get("row_segment")
                has_roster = bool(
                    (self.page_kinds or {}).get("roster")
                    or (self.page_kinds or {}).get("roster_cols")
                    or (isinstance(rs, dict) and (rs.get("roster_pages") or rs.get("roster_cols")))
                )
                self.params = merge_into_params(
                    self.params,
                    self.seg_properties,
                    book_title=self.title,
                    has_roster=has_roster,
                    filter_retired=True,
                )
        if self.page_kinds:
            from .page_kinds import merge_into_params
            self.params = merge_into_params(self.params, self.page_kinds)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "raw_dir": str(self.raw_dir),
            "raw_pattern": self.raw_pattern, "expected_cols": self.expected_cols,
            "chars_per_line": self.chars_per_line, "edition": self.edition,
            **({"chars_per_line_pages": {str(k): v for k, v in sorted(self.chars_per_line_pages.items())}}
               if self.chars_per_line_pages else {}),
            **({"seg_properties": dict(self.seg_properties)}
               if self.seg_properties else {}),
            "dev_set": list(self.dev_set), "n_pages": len(self.all_pages()),
            "sets": {k: list(v) for k, v in self.sets.items()},
            "jiazhu": dict(self.jiazhu),
            "preclean_pages": sorted(self.preclean),
            "preclean": {str(k): v for k, v in sorted(self.preclean.items())},
            "notes": self.notes,
            "iron_gate": self.iron_gate,
            "writing_mode": self.writing_mode, "frame": self.frame, "script": self.script,
            # 墨层：控制台据此决定字块卡缺省显示二值还是灰度（None＝没写＝老行为）
            "ink": (self.ink.token() if self.ink is not None else None),
            # 只给个数，不外泄路径——控制台判「Step5-d 整理本锚定有没有意义」够用了
            "n_references": len(self.references),
            "reference_profile": self.reference_profile.summary(self.all_pages()),
            "rare_charset": self.rare_charset,
            "pitch_prior": self.pitch_prior,
            "page_split": dict(self.page_split), "leaf_layout": self.leaf_layout,
            "top_band_frac": self.top_band_frac, "bottom_band_frac": self.bottom_band_frac,
            "column_grid": self.column_grid, "col_pitch": self.col_pitch, "columns": dict(self.columns),
            "norm_stroke": self.norm_stroke,
            "frame_height": self.frame_height,
            "vline_polyline": self.vline_polyline,
            "font": dict(self.font), "frame_layers": dict(self.frame_layers), "side_frame": dict(self.side_frame),
            "codepoints": dict(self.codepoints),
            "pipeline": self.default_pipeline_id(), "layout": self.layout_of(),
            "in_workspace": self.in_workspace(),
        }

    def in_workspace(self) -> bool:
        """这册书的**原图**在不在当前 `GUJI_WORKSPACE` 下。

        `list_books()` 取的是「引擎仓 books/ ∪ 工作区 books/」的并集，于是**每个**
        工作区下都会看见引擎仓自带的那十册四庫（vol01–vol10），而切到北行日錄工作区
        后它们的原图并不在那里——页数 0、所有产物全空。控制台的册选择器要能把这类
        册标出来，否则切完工作区满屏都是点开全空的册（2026-09-15）。

        判据用**原图目录存不存在**，不用「工作区 books/ 有没有这份 yaml」——
        四庫十册里只有 vol01/vol02 的 yaml 迁进了工作区，vol03–vol10 的 yaml 仍在
        引擎仓，但原图和产物都在工作区里、是能正常跑的册。按 yaml 判会把这八册
        误标成「不属于本工作区」。"""
        try:
            return self.raw_dir.exists()
        except Exception:
            return True

    def default_pipeline_id(self) -> str:
        """这册书默认走哪条管线。控制台按它选后端 Step id 与状态矩阵的管线
        （2026-09-15；2026-11-28 起返回 `guji_default@<版式>`）：前端此前硬编码 `keben_body_v2`，现代印刷本在台上
        每一步都显示「没有产物」——它的产物在 `line_detect/column_crop/
        row_segment_runs` 名下。循环导入：`core.pipeline` 反过来要 `Book`，
        所以在方法里 import。"""
        try:
            from .pipeline import default_pipeline_id
            return default_pipeline_id(self)
        except Exception:
            return "guji_default@grid"

    def layout_of(self) -> str:
        """这册的版式（`core/seg_set.layout_of`）。"""
        try:
            from .seg_set import layout_of
            return layout_of(self)
        except Exception:
            return "grid"


def _expand_pages(raw) -> list[int]:
    """页号表达式 → 页号列表。整数照收，字符串支持 `"10-380"` 与 `"3,9,12-15"`。

    2026-09-15 加。起因：一卷书里装了五种著作（考補萃編第二十卷），五本册配置
    **共用同一批原图**、靠 `pages:` 划分页范围——最长的一本 371 页，
    直接写成整数列表是 371 个数字铺满一行，人没法核对也没法改。
    写 `pages: ["10-380"]` 就一眼看得出边界。

    与 `--pages` 的页号表达式**不是同一套**（那个还支持 `dev_set` 等命名页集，
    见 `cli_v2._parse_pages`）；这里只认数字与区间，因为册配置里不该出现
    「集合名」这种需要回头查自己的东西。
    """
    out: list[int] = []
    for item in raw or []:
        if isinstance(item, int):
            out.append(item)
            continue
        for part in str(item).replace("，", ",").split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part[1:]:                      # 负号不算区间符
                a, _, b = part.partition("-")
                lo, hi = int(a), int(b)
                if hi < lo:
                    raise ValueError(f"pages 区间倒置: {part!r}")
                out.extend(range(lo, hi + 1))
            else:
                out.append(int(part))
    seen: set[int] = set()
    return [p for p in out if not (p in seen or seen.add(p))]


def _load_layout(v) -> str | None:
    from .seg_set import validate_layout
    return validate_layout(v)


def _load_seg_set(v):
    from .seg_set import validate_seg_set
    return validate_seg_set(None if v is None else str(v))


def _load_seg_impl(v):
    from .seg_set import validate_seg_impl
    return validate_seg_impl(v)


def _load_side_frame(raw) -> dict:
    """`side_frame: {even|odd: left|right|none}` → {"even": .., "odd": ..}；写错直接报错。"""
    if not raw:
        return {}
    bad = set(raw) - {"even", "odd"}
    if bad:
        raise ValueError(f"side_frame 只认 even／odd，多了 {sorted(bad)}")
    out = {}
    for k, v in raw.items():
        if v not in ("left", "right", "none"):
            raise ValueError(f"side_frame.{k} 只能是 left／right／none，不是 {v!r}")
        out[str(k)] = str(v)
    return out


def _load_layout_hints(raw) -> dict:
    """`layout_hints:` 先校验形状（错了在读配置时就报），再原样存（键转字符串，进指纹时稳定）。"""
    if not raw:
        return {}
    from ..utils.layout_hints import parse_layout_hints
    parse_layout_hints(raw)
    return {str(k): v for k, v in raw.items()}


def _load_preclean(raw) -> dict[int, list[dict]]:
    """yaml 的 preclean 段 → {页号: [规则, ...]}。

    写法（vol02.yaml 里就有一例）：

        preclean:
          151:
            - kind: horizontal_bar
              y0: 648
              y1: 693
              note: 扫描件上压着的粗黑横条

    坐标是**原图像素**（raw_dir 里那张的尺度），不是任何下游产物的坐标。
    """
    if not raw:
        return {}
    out: dict[int, list[dict]] = {}
    for page, rules in raw.items():
        if isinstance(rules, dict):
            rules = [rules]
        out[int(page)] = [dict(r) for r in rules]
    return out


def _page_kinds_of(params) -> dict:
    """`BookSpec.page_kinds`：从合并好的 `params` 里读（新老写法殊途同归，`effective_book_dict` 已把各层 page_kinds 翻进 params）。"""
    from .page_kinds import kinds_from_params
    return kinds_from_params(params if isinstance(params, dict) else None)


def _load_book_params(raw) -> dict[str, dict]:
    """yaml 的顶层 `params:` 段 → `{step_id: {字段: 值}}`。跟
    `core/pipeline.py::load_pipeline` 里对管线 yaml `params:` 的校验同一个理由：
    形状错了要在读配置时就报，不要拖到某个 Step 用 `**kv` 构参数时才报出一个
    不好懂的 `TypeError`。不在这里校验 `step_id` 是不是已注册的 Step——那要
    `import open_guji_cv.steps` 触发注册，`core/book.py` 不该为此绑定 steps 包，
    合并时（`core/engine.py`）交给 `STEPS[sid].spec.params(**kv)` 自然报错。
    """
    if not raw:
        return {}
    if not isinstance(raw, dict) or any(not isinstance(v, dict) for v in raw.values()):
        raise ValueError("书 yaml 的 params: 必须是 {step_id: {字段: 值}}")
    from .decide_names import fold_admit_params      # 收尾步 char_decide／seed_admit 新旧键并认（P3a-1）；同时写报错
    raw = fold_admit_params(raw)
    return {str(k): dict(v) for k, v in raw.items()}


def _workspace_books_dir() -> Path | None:
    """工作区里的 `books/`（有 `GUJI_WORKSPACE` 才有）。

    2026-09-14 起优先于引擎仓；**2026-09-15 起是唯一来源**（用户裁定）。
    册配置是「这本书的数据」，按数据边界（overview `数据边界-三仓各管什么.md`）
    该落工作区。十册四庫的 yaml 在 `guji-workspace/96mid1ogzk-欽定四庫全書總目武英殿刻本/books/`。
    """
    from .workspace import books_dir
    d = books_dir()
    return d if d is not None and d.is_dir() else None


def _book_yaml_path(book_id: str, books_dir: Path | None = None) -> Path:
    """显式 `books_dir` > 工作区 `books/`。**不再回退引擎仓**（2026-09-15）。

    册配置是「这本书的数据」，按三仓数据边界该落工作区。此前引擎仓 `books/`
    是兜底，结果两边同名 yaml 打架：四庫工作区那份 vol01 是 18 行精简版，
    盖住引擎仓 59 行的完整版，`references` 段静默丢掉——而它的 `align_ref`
    产物明明跑出来了。这种「改了没反应 / 声明莫名其妙少一块」的坑不该留。
    """
    if books_dir is not None:
        return books_dir / f"{book_id}.yaml"
    ws_dir = _workspace_books_dir()
    if ws_dir is None:
        raise FileNotFoundError(
            f"没设 GUJI_WORKSPACE，找不到册 {book_id} 的定义。"
            f"册配置只读工作区的 books/（2026-09-15 起），"
            f"跑真书前先 export GUJI_WORKSPACE=/path/to/<书>-workspace")
    return ws_dir / f"{book_id}.yaml"



def parse_cells_spec(pages: str, book: str) -> set[str]:
    """`cells:4:1:21,6:8:1` → `{"bxgb:4:1:21", "bxgb:6:8:1"}`（2026-09-17）。

    用户「输入 4:1:21 就显示那张卡」：人裁时报出一个字位要立刻调卡对着看，
    不必先猜它在哪一页。书号可省（省了补 `book`），逗号/空格/中文逗号都当分隔符。

    返回值进 `cards()` 的 `only_ids`，与点名清单 `list:` 同一条通路，因此同样
    **不受 only / 顺序闸 / 已裁去重约束**——点名要看的就得出得来，否则「它已自动
    进库」或「旁边切线没裁」会把它静默吞掉，人对着空面板分不清是没问题还是被吞了。
    """
    raw = pages[len("cells:"):].replace("，", ",").replace(" ", ",")
    ids = {tok if tok.count(":") >= 3 else f"{book}:{tok}"
           for tok in (t.strip() for t in raw.split(",")) if tok}
    if not ids:
        raise ValueError(f"cells: 里没有可用的坐标：{pages!r}")
    bad = sorted(i for i in ids if i.count(":") < 3 or not i.split(":")[1].isdigit())
    if bad:
        raise ValueError(f"坐标要写成 页:列:格（可带书号），这些不对：{bad}")
    return ids


def _load_page_switches(rel, book_id: str) -> dict[str, dict[int, dict]]:
    from .page_switch import load
    return load(rel, str(book_id))


def load_book(book_id: str, books_dir: Path | None = None) -> BookSpec:
    path = _book_yaml_path(book_id, books_dir)
    if not path.exists():
        raise FileNotFoundError(f"没有这册书的定义: {path}")
    from .book_config import effective_book_dict, group_codepoints
    d = effective_book_dict(path)       # 册 yaml ∪ 基础配置 ∪ 运行覆盖（都没有时就是册 yaml 本身）
    raw_dir = Path(d["raw_dir"])
    if not raw_dir.is_absolute():
        # 相对路径优先按工作区解释（原图已随书迁到 guji-workspace 的书目录），
        # 没设 GUJI_WORKSPACE 时退回仓根——引擎自带的小样本仍在仓内。
        from .workspace import raw_root
        raw_dir = raw_root() / raw_dir
    return BookSpec(
        id=d.get("id", book_id), title=d.get("title", book_id), raw_dir=raw_dir,
        raw_pattern=d.get("raw_pattern", "{page}.png"),
        # yaml 里显式写 null = 现代链「由探测给」，不是「没写、用默认」——两者要分开：
        # 没写走刻本默认（9 / 21），写了 null 就是 None。2026-09-15 加，见三模式方案 §六.1。
        expected_cols=(None if "expected_cols" in d and d["expected_cols"] is None
                       else int(d.get("expected_cols", 9))),
        chars_per_line=(None if "chars_per_line" in d and d["chars_per_line"] is None
                        else int(d.get("chars_per_line", 21))),
        chars_per_line_pages=_load_cpl_pages(d.get("chars_per_line_pages")),
        page_switches=_load_page_switches(d.get("page_switches"), d.get("id", book_id)),
        edition=d.get("edition", "keben"),
        dev_set=[int(p) for p in d.get("dev_set", [])],
        sets={str(k): [int(p) for p in v]
              for k, v in (d.get("sets") or {}).items()},
        jiazhu=dict(d.get("jiazhu") or {}),
        bottom_gap=(None if d.get("bottom_gap") is None else float(d["bottom_gap"])),
        period_prior=(None if d.get("period_prior") is None else float(d["period_prior"])),
        source_rev=(None if d.get("source_rev") is None else int(d["source_rev"])),
        outer_shift={str(k): float(v) for k, v in (d.get("outer_shift") or {}).items()},
        outer_gap={str(k): float(v) for k, v in (d.get("outer_gap") or {}).items()},
        frame_layers={str(k): int(v) for k, v in (d.get("frame_layers") or {}).items()},
        frame_declared={str(k): int(v) for k, v in (d.get("frame_declared") or {}).items()},
        side_frame=_load_side_frame(d.get("side_frame")),
        pages=_expand_pages(d.get("pages")),
        preclean=_load_preclean(d.get("preclean")),
        pipeline=(None if d.get("pipeline") is None else str(d["pipeline"])),
        seg_set=_load_seg_set(d.get("seg_set")),
        seg_impl=_load_seg_impl(d.get("seg_impl")),
        layout=_load_layout(d.get("layout")),
        layout_hints=_load_layout_hints(d.get("layout_hints")),
        page_layout_layers=tuple((str(n), r) for n, r in (d.get("page_layout_layers") or ())),
        legacy_params_hash={str(k): [str(v[0]), str(v[1])] for k, v in (d.get("legacy_params_hash") or {}).items()},
        page_kinds=_page_kinds_of(d.get("params")),
        seg_properties=dict(d.get("seg_properties") or {}),
        notes=d.get("notes", ""),
        iron_gate=bool(d.get("iron_gate", True)),      # 缺省开（sheldon 10-23 定；11-03 起 load_book 与 dataclass 缺省一致）
        references=[dict(r) for r in (d.get("references") or [])],
        reference_profile=_load_ref_profile(d.get("reference_profile"), d.get("references"), book_id),
        rare_charset=_load_rare_charset(d.get("rare_charset"), book_id),
        writing_mode=str(d.get("writing_mode", "vertical-rl")),
        frame=str(d.get("frame", "ruled")),
        script=str(d.get("script", "trad")),
        pitch_prior=(None if d.get("pitch_prior") is None else float(d["pitch_prior"])),
        page_split=dict(d.get("page_split") or {}),
        leaf_layout=str(d.get("leaf_layout", "single")),
        top_band_frac=(None if d.get("top_band_frac") is None else float(d["top_band_frac"])),
        bottom_band_frac=(None if d.get("bottom_band_frac") is None
                          else float(d["bottom_band_frac"])),
        column_grid=bool(d.get("column_grid", False)),
        norm_stroke=(None if d.get("norm_stroke") is None else int(d["norm_stroke"])),
        frame_bar_strategy=str(d.get("frame_bar_strategy") or "side_gap"),
        binarized_input=bool(d.get("binarized_input", False)),
        faint_binarize=_parse_faint_binarize(d),
        faint_binarize_thr=_parse_faint_thr(d),
        ink=_parse_ink(d.get("ink")),
        col_pitch=(None if d.get("col_pitch") is None else float(d["col_pitch"])),
        columns=dict(d.get("columns") or {}),
        frame_height=(None if d.get("frame_height") is None
                      else float(d["frame_height"])),
        vline_polyline=bool(d.get("vline_polyline", True)),
        font=dict(d.get("font") or {}),
        codepoints={**group_codepoints(path), **_ws_codepoints(path),
                    **{str(k): str(v) for k, v in (d.get("codepoints") or {}).items()}},
        step6_ai=str(d.get("step6_ai") or ""),
        params=_load_book_params(d.get("params")),
        cv_version=(None if d.get("cv_version") is None else str(d["cv_version"])),
        corpus=_parse_corpus_pin(d.get("corpus")),
        corpus_dev=bool(d.get("corpus_dev", False)),
        glyph_pin=_parse_glyph_pin(d.get("glyph_pin")),
        pua_table_pin=_parse_pua_table_pin(d.get("pua_table_pin")),
        model=_parse_model_pin(d.get("model")),
        code=_parse_code_pin(d.get("code")),
        freeze=_load_freeze(d.get("freeze"), book_id),
        gaps=load_gaps(d.get("gaps"), book_id),
    )


def _load_cpl_pages(raw) -> dict[int, int]:
    """`chars_per_line_pages:` → `{页: 格数}`。键可写整数或区间字符串（同 `pages:`，如 `"2-9": 14`）。"""
    if not raw:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"chars_per_line_pages 要写成 {{页: 每列格数}}，不是 {type(raw).__name__}")
    out: dict[int, int] = {}
    for k, v in raw.items():
        n = int(v)
        if n <= 0:
            raise ValueError(f"chars_per_line_pages[{k!r}] = {v!r}：每列格数要是正整数")
        for pg in _expand_pages([k]):
            out[int(pg)] = n
    return out


def _parse_faint_binarize(d: dict) -> tuple:
    """册配置 `faint_binarize`：页号整数列表（点名页）。写错一律报错，不静默变空：
    非列表（`15`、`"4-5"`、`{15: 185}`、`true`）、元素不是整数（`15.7`、`"15"`）、页号 < 1、同时写了 `ink` 都抛 ValueError。"""
    v = d.get("faint_binarize")
    if v is None or (isinstance(v, (list, tuple)) and len(v) == 0):
        return ()
    if not isinstance(v, (list, tuple)):
        raise ValueError(f"册配置 faint_binarize 要写页号整数列表（如 [4, 5, 9]），收到 {v!r}")
    out = []
    for x in v:
        if isinstance(x, bool) or not isinstance(x, int) or x < 1:
            raise ValueError(f"册配置 faint_binarize 的元素要是 ≥1 的整数页号，收到 {x!r}（整个值 {v!r}）")
        out.append(int(x))
    if d.get("ink") is not None:
        raise ValueError("册配置 faint_binarize 与 ink 不能同时写（写了 ink 的册读墨层二值图，faint_binarize 不起作用）")
    return tuple(sorted(set(out)))


def _parse_faint_thr(d: dict) -> int:
    v = d.get("faint_binarize_thr", 185)
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 254:
        raise ValueError(f"册配置 faint_binarize_thr 要是 1–254 的整数，收到 {v!r}")
    return int(v)


def _parse_ink(raw):
    from ..utils.ink import parse_ink
    return parse_ink(raw)


def _load_ref_profile(raw, refs, book_id: str):
    from .ref_profile import load_reference_profile
    try:
        return load_reference_profile(raw, [dict(r) for r in (refs or [])])
    except ValueError as e:
        raise ValueError(f"册 {book_id}：{e}") from None


def _load_rare_charset(raw, book_id: str):
    from .ref_profile import load_rare_charset
    try:
        return load_rare_charset(raw)
    except ValueError as e:
        raise ValueError(f"册 {book_id}：{e}") from None


def _ws_codepoints(book_yaml: Path) -> dict[str, str]:
    """工作区级码位归一（2026-10-24 sheldon 定「码位归一放字形库这一层，不放每册」）：与 `books/` 同级的
    `config/codepoints.yaml` 顶层 `codepoints:`，同一工作区（同一字形库）的各册共用；册 yaml 的 `codepoints:` 逐条覆盖它。
    没有这个文件 → 空，行为同以前。"""
    p = book_yaml.parent.parent / "config" / "codepoints.yaml"
    if not p.exists():
        return {}
    from .yaml_cache import load_yaml_cached
    d = load_yaml_cached(p) or {}
    m = d.get("codepoints") or {}
    if not isinstance(m, dict):
        raise ValueError(f"{p} 的 codepoints: 应是映射（另一码位: 指定码位），现在是 {type(m).__name__}")
    return {str(k): str(v) for k, v in m.items()}


def _parse_code_pin(v) -> int | None:
    from .book_code import parse_pin
    return parse_pin(v)


def _parse_model_pin(v) -> int | None:
    from .model_pack import parse_pin
    return parse_pin(v)


def _parse_corpus_pin(v) -> int | None:
    from .corpus_pin import parse_pin
    return parse_pin(v)


def _parse_pua_table_pin(v) -> int | None:
    from .pua_table_pin import parse_pin
    return parse_pin(v)


def _parse_glyph_pin(v) -> int | None:
    from .glyph_pin import parse_pin
    return parse_pin(v)


def _load_freeze(v, book_id: str) -> dict:
    """册 yaml 的 `freeze:` 段（GUJI-601）必须是映射；写错了给一句清楚的错，别让所有命令崩在 .items()。"""
    if not v:
        return {}
    if not isinstance(v, dict):
        raise ValueError(f"册 {book_id} 的 freeze: 应是映射（at、cv_version、snapshot 或 manifest），"
                         f"现在是 {type(v).__name__}：{v!r}")
    return {str(k): x for k, x in v.items()}


GAP_KINDS = ("原书缺", "未拍")
_GAP_KEYS = {"after_page", "what", "kind", "est_chars", "evidence"}


def load_gaps(v, book_id: str) -> list[dict]:
    """册 yaml 的 `gaps:` → 校验过的缺页记录（按 `after_page` 排序）。写错了给一句清楚的错（`BookConfigError`）。

    `after_page` 可以是 0（缺在第一张图之前）；同一页后面只许一条（一段连续缺页写成一条）。"""
    from .book_config import BookConfigError
    if not v:
        return []
    if not isinstance(v, list):
        raise BookConfigError(f"册 {book_id} 的 gaps: 应是列表，每条一段缺页；现在是 {type(v).__name__}")
    out, seen = [], set()
    for i, g in enumerate(v):
        where = f"册 {book_id} 的 gaps 第 {i + 1} 条"
        if not isinstance(g, dict):
            raise BookConfigError(f"{where} 应是映射（after_page、what、kind…），现在是 {g!r}")
        extra = set(g) - _GAP_KEYS
        if extra:
            raise BookConfigError(f"{where} 有不认识的键 {sorted(extra)}；只认 {sorted(_GAP_KEYS)}")
        ap = g.get("after_page")
        if isinstance(ap, bool) or not isinstance(ap, int) or ap < 0:
            raise BookConfigError(f"{where}：after_page 要写图片页号（≥0 的整数），现在是 {ap!r}")
        what = g.get("what")
        if not isinstance(what, str) or not what.strip():
            raise BookConfigError(f"{where}：what 必填，照书上写缺了什么（如「卷九叶九、叶十」）")
        kind = g.get("kind", "原书缺")
        if kind not in GAP_KINDS:
            raise BookConfigError(f"{where}：kind 只能是 {'／'.join(GAP_KINDS)}，现在是 {kind!r}")
        if ap in seen:
            raise BookConfigError(f"{where}：第 {ap} 页之后已有一条缺页；连续缺的合成一条")
        seen.add(ap)
        rec = {"after_page": ap, "what": what.strip(), "kind": kind}
        if g.get("est_chars") is not None:
            n = g["est_chars"]
            if isinstance(n, bool) or not isinstance(n, int) or n < 0:
                raise BookConfigError(f"{where}：est_chars 要是 ≥0 的整数，现在是 {n!r}")
            rec["est_chars"] = n
        if g.get("evidence") is not None:
            rec["evidence"] = str(g["evidence"])
        out.append(rec)
    return sorted(out, key=lambda r: r["after_page"])


def gaps_for_pages(gaps: list[dict], pages: list[int]) -> list[dict]:
    """一批导出页（一章）里落着的缺页：`after_page` 是这批里的页（缺在章末的也归这一章），
    `after_page` = 0（缺在第一张图之前）归含第 1 页的那一批。"""
    ps = set(pages)
    return [g for g in gaps if g["after_page"] in ps or (g["after_page"] == 0 and 1 in ps)]


def gap_note(g: dict) -> str:
    """缺页在文字版里的一行注记，如「〔原书此处缺卷九叶九、叶十，约 830 字〕」（网站文字版与 Step9 稿同一写法）。"""
    head = "原书此处缺" if g.get("kind", "原书缺") == "原书缺" else "此处未拍"
    n = g.get("est_chars")
    return f"〔{head}{g['what']}" + (f"，约 {n} 字" if n else "") + "〕"


def list_books(books_dir: Path | None = None) -> list[str]:
    """工作区 `books/` 里的册（显式传 `books_dir` 则只看它）。

    2026-09-15 起**不再并上引擎仓那份**：并集会让每个工作区都看见别的工作区的册
    （切到北行日錄还列着十册四庫，页数全 0、产物全空），也是两份 yaml 打架的由来。
    """
    d = books_dir if books_dir is not None else _workspace_books_dir()
    if d is None or not d.exists():
        return []
    return sorted(p.stem for p in d.glob("*.yaml"))


#: 顶层 `codepoints:` 块——键行以两个空格缩进（yaml 里手写的都是这个缩进）。
_CODEPOINTS_BLOCK_RE = re.compile(r"^codepoints:\n(?:[ \t]+\S.*\n?)*", re.MULTILINE)


def set_codepoints(book_id: str, mapping: dict[str, str], books_dir: Path | None = None) -> None:
    """定向文本编辑 book yaml 的顶层 `codepoints:` 字段（书级码位配置，字形库 11 §〇）。

    理由：这份 yaml 满是手写中文注释，`yaml.safe_dump`
    整体重写会把注释冲掉，所以只在原文里改/插这一块，不碰其余内容。

    `mapping` 空字典时删掉整块（等于不配置，回到加这个字段之前的行为）；
    非空时整块替换/追加成 `codepoints:\\n  <另一码位>: <本书指定码位>\\n  ...`。
    """
    path = _book_yaml_path(book_id, books_dir)
    if not path.exists():
        raise FileNotFoundError(f"没有这册书的定义: {path}")
    text = path.read_text(encoding="utf-8")
    block = ("codepoints:\n" + "".join(f"  {k}: {v}\n" for k, v in mapping.items())
             if mapping else "")
    if _CODEPOINTS_BLOCK_RE.search(text):
        text = _CODEPOINTS_BLOCK_RE.sub(block, text, count=1)
    elif block:
        if not text.endswith("\n"):
            text += "\n"
        text += block
    path.write_text(text, encoding="utf-8")
