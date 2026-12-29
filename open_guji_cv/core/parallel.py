"""页级并行的审查登记（2026-10-20）：哪些 Step 审过、可以 `--jobs N` 按页并行跑。

## 为什么不直接在 Step 上标 `StepSpec.parallel_safe=True`

`parallel_safe` 写在 Step 模块里，而 Step 模块的源码进 `code_hash`（`core/engine.py::code_hash`）：
给 `glyph_match` 加这一个关键字参数，四庫各册 Step5 以下全线判过期、整册重算——可并行与否
根本不改产物（计算在子进程、落盘在主进程，产物逐字节相同，见 `Engine._run_one_step_parallel`）。
所以审查结论登记在这里：本模块不在任何 Step 的 `code_deps` 里，改它不动指纹。
`StepSpec.parallel_safe` 照旧认（`border_detect`／`line_detect` 早就标在 Step 上），两处任一为真即可。

## 登记纪律（同 `StepSpec.parallel_safe` 的文档）

标错的代价是**静默数据错误**，不是报错。每一条都要写清审过什么：没有跨页累积状态；
一次性初始化（字形库、模型）在每个 worker 里各建一份不出错；只写按页隔离的东西；
读的外部状态（字形库、人裁）在一次跑批里不变。最后一道是实测：同一批页串行与并行跑，
产物 sha256 逐页相同（`scripts/parallel_equivalence.py`）。

## 内存

每个 worker 各自加载一份重资源。`mem_gb` 是**单个 worker 的峰值常驻内存**（实测），
引擎按本机可用内存把进程数压下来，免得并行把机器拖进换页——慢过串行，或被 OOM 杀掉。
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ParallelAudit:
    mem_gb: float
    """单个 worker 的峰值常驻内存（GB，实测，留了余量）。"""
    note: str
    """审了什么、怎么验的。"""
    warm_first: bool = False
    """先在主进程跑一页把进程级缓存建好，再 fork（子进程写时复制共享），见 `Engine._run_one_step_parallel`。"""
    serial_when: tuple[str, ...] = ()
    """这些布尔参数开着时退回串行：审查只覆盖缺省路径，开关打开后另有跨页状态（如在线大模型的盘上缓存）。"""


AUDITED: dict[str, ParallelAudit] = {
    "cell_shrink": ParallelAudit(
        mem_gb=0.5,
        note="run_page 只读本页 cells／column_windows／列图与原图（印章遮挡），写的只有本页键的字块图"
             "（`cache.put`，原子写；清缓存与记戳在主进程）；extractor／crop_quality／frame_bar_strategy／"
             "seam 无模块级可变状态。第四册 46 页串行／4 进程产物与 8436 张字块图逐个相同，"
             "墙钟 27.8 s → 9.1 s，单进程 0.19 GB（2026-10-20）。"),
    "border_detect_gate": ParallelAudit(
        mem_gb=0.5,
        note="闸1：run_page 只读本页原图（判页型）、borders／line_index／page_survey 产物，不写缓存；"
             "页型模型（pagetype_model，缺省关）按参数缓存在 step 上，只读。vol06 150 页串行／4 进程产物 sha 逐页相同（2026-10-21）。"),
    "seal_detect": ParallelAudit(
        mem_gb=0.5,
        note="run_page 只读本页原图与 borders 产物、册参数（overrides／stain_pages），不写缓存、不写别的产物；"
             "模板与模板笔画是读 config/seal_templates 的 lru_cache（只读，每个 worker 各读一份，几十 KB）；"
             "无别的模块级可变状态。耗时统计（2026-11-03）查出它串行、并行效率 0.25、每单约 4 分钟。"
             "全唐文 05 12 页（6065×4296）、殿本 05／06／30 卷首卷末 24 页（含 5 方印）串行／4 进程产物 sha 逐页相同，并行效率 0.94；单进程峰值 0.27 GB（2026-11-03）。"),
    "invert_detect": ParallelAudit(
        mem_gb=0.5,
        note="Step0 反色带：run_page 只读本页原图（`ctx.raw_page`，已登记 preclean 的页读修好的图）与册参数 min_flipped，"
             "`detect_inverted` 是纯函数，无模块级可变状态，不写缓存、不写别的产物。耗时统计（2026-11-04）查出它串行、并行效率 0.25。"
             "殿本 vol11／13／17 新旧两版图源 78 页（其中 4 页报出反色带）、全唐文 05 12 页、史記 8 页、北行 8 页、殿本卷首卷末 24 页"
             "串行／4 进程产物 sha 逐页相同（2026-11-04）。"),
    "cell_state": ParallelAudit(
        mem_gb=0.8,
        note="4c 格况（2026-12-11，CV0 性能复查第二轮）：run_page 只读本页 glyph_match／align_ref／char_index／cells／seals 产物、"
             "本页原图（`ctx.raw_page`）与字块图（`ctx.image` 缺图时惰性重生写的是本页的键）；模块级状态只有印章模板的 lru_cache"
             "（`occlusion.load_seal_templates`，只读）与 `alt_view` 的按键 lru_cache；备选列一遍用 ContextVar（`alt_override`），"
             "进程内各自设各自还原。不写缓存以外的东西、不写别的产物。任务库 12-08～12-11 串行 12.7 h（每单约 19 s、103 页、只用 1 核），"
             "87% 在解码原图。单进程峰值 p50 0.27 GB、p99 2.5 GB（含同进程别的步），按 0.8 GB 登记。"
             "史記 42（39 页）串行／4 进程产物 sha 逐页相同（2026-12-11）。当时线上 A/B 墙钟没省，没登记；12-28 复查（12-23～28 串行 11.3 h、0.99 核、4,350 次）本机脉经 05 共 60 页再核：串行／4 进程产物 sha 逐页相同，墙钟 52 s → 17 s，登记。"),
    "column_geometry": ParallelAudit(
        mem_gb=0.6,
        note="2 列几何（2026-12-28，CV0 性能复查第五轮）：run_page 只读本页 column_windows／column_bands／column_ends／"
             "border_detect_gate_manifest／line_index 产物与本页列图（`ctx.image` 缺图时惰性重生写的是本页的键）；"
             "page 级 period 记账、表格列、卷首页都来自参数（跑批内不变）。本模块与 code_deps 里没有模块级可变状态"
             "（row_boundaries 的 lru_cache 都是函数内局部的）。不写缓存以外的东西、不写别的产物。"
             "任务库 12-23～28 串行 3.7 h、0.97 核、4,859 次。脉经 05 共 60 页串行／4 进程产物 sha 逐页相同（含 1 页两边同样报 StaleRenderError），热缓存墙钟 16.8 s → 9.3 s。"),
    "column_warp": ParallelAudit(
        mem_gb=0.5,
        note="run_page 只读本页原图、borders、闸1 manifest 与册配置（frame_layers／outer_gap），"
             "写的只有本页键的列图（column_raw／column_image，`cache.put` 原子写；清缓存与记戳在主进程）；"
             "column_projection／column_triage 无模块级可变状态。vol06 150 页串行／4 进程产物 sha 逐页相同，1332 列的两种列图逐张相同（2026-10-21）。"),
    "column_band": ParallelAudit(
        mem_gb=0.5,
        note="run_page 只读本页原图、borders、闸1 manifest 与册配置（frame_layers／outer_gap），"
             "写的只有本页键的列图（column_banded，`cache.put` 原子写；清缓存与记戳在主进程）；"
             "column_projection／column_triage 无模块级可变状态。vol06 150 页串行／4 进程产物 sha 逐页相同，1332 列的两种列图逐张相同（2026-10-21）。"),
    "column_end": ParallelAudit(
        mem_gb=0.5,
        note="run_page 只读本页原图、borders、闸1 manifest 与册配置（frame_layers／outer_gap），"
             "写的只有本页键的列图（column_image，`cache.put` 原子写；清缓存与记戳在主进程）；"
             "column_projection／column_triage 无模块级可变状态。vol06 150 页串行／4 进程产物 sha 逐页相同，1332 列的两种列图逐张相同（2026-10-21）。"),
    "column_gate": ParallelAudit(
        mem_gb=0.5,
        note="闸2：run_page 只读本页 column_windows、闸1 manifest、line_index 与本页列图"
             "（`ctx.image` 缺图时惰性重生写的是本页的键），页级先验只用本页各列。vol06 150 页串行／4 进程产物 sha 逐页相同（2026-10-21）。"),
    "row_segment_gate": ParallelAudit(
        mem_gb=0.5,
        note="闸3：run_page 只读本页 cells、闸1 manifest 与本页列图（`eval.rulers._col_profile`，只读缓存）。vol06 150 页串行／4 进程产物 sha 逐页相同（2026-10-21）。"),
    "align_ref": ParallelAudit(
        mem_gb=1.2, warm_first=True,
        note="run_page 只读本页 glyph_match／rare_candidates／cells 产物与整理本；整理本字流、8-gram 索引、"
             "证人、坐标行表都是按输入记忆的 lru_cache（`_corpus_text`／`_corpus_index`／"
             "`_witnesses_for_book_cached`／`align_ref_coord.ref_lines`），`_UNITS` 是按值共用的不可变单元。"
             "warm_first：主进程先跑一页把整理本索引建好（约 10 s），fork 后共享。不写缓存、不写别的产物。vol06 150 页串行／4 进程产物 sha 逐页相同（2026-10-21）。"),
    "context_decide": ParallelAudit(
        mem_gb=1.0, warm_first=True, serial_when=("enable_online_llm",),
        note="run_page 只读本页 glyph_match／rare_candidates 产物；LM 与选字策略按 (策略, 语料指纹, 门槛, 异体表) "
             "缓存在 step 上（`_decider`），打分只读；ai_evidence 按指纹读文件。warm_first：主进程先跑一页建 LM。"
             "在线大模型（enable_online_llm，缺省关）要写盘上缓存与调用日志、按次限流，开着时退回串行。vol06 150 页串行／4 进程产物 sha 逐页相同（2026-10-21）。"),
    "row_segment": ParallelAudit(
        mem_gb=1.5, warm_first=True,   # 2026-12-08 起 1.5：文渊阁各书实测单 worker 约 0.8 GB，原 4.0 让 16GB/4核机只跑 2 进程（并行效率 0.36）。
        # 全唐文 001 大页（11-25）实测约 4 GB 会 OOM：这类书设 GUJI_PARALLEL_MEM_GB_ROW_SEGMENT=4 压回去
        # warm_first（2026-12-22 CV0）：每个 worker 原先各读一份整个工作区的单字决定表（decisions/，史記 141 MB 文件 →
        # 约 0.85 GB 对象，worker 峰值 1.0 → 1.8 GB；#30599、#30657 OOM）。主进程先跑一页建好再 fork 共享：
        # 史記 01 共 30 页 4 进程，整组 PSS 峰值 5.7 → 2.4 GB，墙钟 48 → 51 s，产物逐字节相同。
        note="run_page 只读本页 gate_manifest／column_windows／列图与册级人裁表（lookup，只读），"
             "U-Net 裁判是进程内单例（get_judge），每个 worker 各载一份；列图惰性再生写的是本页的键，"
             "改戳走 ImageCache 的锁。第四册 46 页串行／4 进程产物 sha 逐页相同，墙钟 65 s → 26 s；worker 里 torch 1 线程（2026-10-20）。"),
    "cut_gate": ParallelAudit(
        mem_gb=1.5,
        note="出口闸（2026-12-08，CV0 性能复查）：run_page 只读本页 column_geometry／column_windows／cells／闸1 manifest、"
             "本页列图与原图（`ctx.image` 缺图时惰性重生写的是本页的键），`row_segment_gate._col_profile` 只读缓存；"
             "模块级状态只有判官／字框质量模型的加载缓存（`boundary_net.load` lru_cache、`cell_quality._NETS`／`_CALIBS`），"
             "加载后只读，每个 worker 各载一份；不写缓存以外的东西、不写别的产物。任务库近 7 天串行 93 h、每页 4 s、只用 1 核。"
             "峰值常驻 1.5 GB（perf_step.peak_rss_mb 最大值）。串行／并行产物等价见任务库 A/B（PR 里列单号）。"),
    "context_layered": ParallelAudit(
        mem_gb=0.6, warm_first=True,
        note="4b 语料上下文意见（2026-12-24）：run_page 只读本页 glyph_match／align_ref；计数索引 `ctx_ngram.shared()` 是 lru_cache 单例、"
             "加载后只读（约 0.2 GB），查表是纯函数；warm_first：主进程先载好，fork 后共享。不写缓存、不写别的产物。"),
    "context_rank": ParallelAudit(
        mem_gb=3.0, warm_first=True,
        note="4b 按上下文排序（2026-12-08，CV0 性能复查）：run_page 只读本页 glyph_match／glyph_analyzer／context_decision／align_ref，"
             "前后文只取本页；填空模型 `ctx_fill.shared()` 是 lru_cache 单例，`CtxLM._logp` 按 (左文, 右文) 记忆、`_fam` 按字记忆，"
             "都是纯函数的缓存，命中与否不改结果；worker 里 torch 1 线程（与串行同，`cell_quality` 等早把主进程压到 1 线程）。"
             "warm_first：主进程先跑一页把 SikuRoBERTa 载好（约 0.4 GB），fork 后共享。`_logp` 缓存每条是整张词表 logp（约 120 KB），"
             "各 worker 各攒一份，故登记 3.0 GB（串行实测峰值 3.5–9.5 GB 是整册攒满缓存）。不写缓存、不写别的产物。"
             "任务库近 7 天串行 100 h、每页 12 s。串行／并行产物等价见任务库 A/B（PR 里列单号）。"),
    "glyph_near": ParallelAudit(
        mem_gb=4.0, warm_first=True,
        note="3b 形近字判别（2026-12-08，CV0 性能复查）：run_page 只读本页 glyph_match／char_index、本页原图与字块图"
             "（`ctx.image` 缺图时惰性重生写的是本页的键）；模块级状态只有方法与网络的加载缓存"
             "（`near_methods._CACHE`、`sim_cnn._NETS`、`groups.methods._HEADS`、`ids_whole._CACHE`、`ids_parts._HOG_CACHE`），"
             "按路径／参数／输入记忆，加载后只读；不写缓存以外的东西、不写别的产物。warm_first：主进程先跑一页把本页触发的方法载好，"
             "fork 后共享。任务库近 7 天串行约 33 h、只用 1 核；cv≥0.10.35 单进程峰值 0.4–3.9 GB（全唐文大），"
             "0.10.34 曾到 10.5 GB（已不复现），按 4 GB 登记只开 2–3 个进程。串行／并行产物等价见任务库 A/B（PR 里列单号）。"),
    "glyph_match": ParallelAudit(
        mem_gb=1.5, warm_first=True,
        note="字形库匹配器走 seeding.cached_matcher_from_db 的进程级缓存；warm_first（2026-10-20 晚）：主进程先跑一页"
             "把它建好，fork 后各 worker 共享，不再各建一份。库含字体域（约 17.4 万条，特征矩阵 1.2 GB）时这件事要紧："
             "各建一份是每进程约 2 分钟、3.4–3.7 GB；匹配器特征另有盘上缓存（`seeding._matcher_arrays`，mmap 共享页缓存）；"
             "人裁例数、借用名单按库指纹缓存在 step 实例上，只读。格级复用读的是本步旧产物，"
             "本步产物只由主进程写。cell_budget_s 是按墙钟的每格预算（缺省关）：开着时并行"
             "让单格变慢就可能多出 timeout 格——与换台机器跑同一性质，不是并行特有。"
             "第四册 46 页串行／4 进程产物 sha 逐页相同，墙钟 231 s → 80 s，单 worker 峰值 0.53 GB（库 18,474 条，未导字体域）（2026-10-20）。"
             "按 runbook S6 导了 jigmo、iming 字体域（glyph.db 3.1 GB）后，vol06 实测单 worker 3.4–3.7 GB，"
             "原登记 1 GB 让 4 进程在 14.3 GB 的容器里被 OOM 杀（M9 基线，GUJI-636），曾改登记 3.6 GB。"
             "warm_first 与特征缓存之后（GUJI-647）每个 worker 不再自建匹配器：vol06 冷启动主进程峰值 2.2 GB、"
             "主进程加 4 个 worker 合计 PSS 2.6 GB，按 3.6 算 13 GB 的容器只开得出 2 个进程，改登记 1.5 GB 留余量。"),
    "rare_candidates": ParallelAudit(
        mem_gb=1.5, warm_first=True,
        note="审查（2026-10-20）：缓存都只按输入记忆（_emb_cache／_fwd_cache／_gw_cs 用 is 比对，_real_slots 按值），"
             "落盘都是带 pid 的临时文件 + os.replace；每页单独组批、eval 模式无随机。前置：emb 索引在 fork 前已在盘上"
             "（`RareCandidatesStep.parallel_warm` 在主进程建，缺盘时只建一次）；跑批期间不改字形库、checkpoint、fonts、册 yaml。"
             "第四册 46 页串行／4 进程产物 sha 逐页相同，墙钟 65 s → 23.5 s，单进程 1.06 GB（2026-10-20）。"),
    "cell_traits": ParallelAudit(
        mem_gb=1.0,
        note="3d：run_page 只读本页 char_index／glyph_match／cells／seals 产物、本页原图与本页字块图（`ctx.image` 缺图时惰性重生写的是本页的键），"
             "同字参照与墨量中位都只取本页（模块头「同字参照只取本页」）；clustering.cell_traits／extractor 无模块级可变状态"
             "（extractor 里两个缓存是函数内局部的）。不写缓存以外的东西、不写别的产物。"
             "整册体检 read-3d-vol 查出它串行、每页约 40 秒（2026-11-30）。"
             "漢書 01（字块缓存全冷、要惰性重生）与史記 42（缓存已热）各 40 页串行／4 进程产物 sha 逐页相同（`scripts/parallel_equivalence.py`）；"
             "墙钟：漢書 40 页约 1,720 s → 281 s（并行效率 0.97，耗时几乎全在重生字块），史記热缓存 40 页 3 s（3d 本身每页约 0.1 s）（2026-11-30）。"),
    "glyph_candidate": ParallelAudit(
        mem_gb=1.5, warm_first=True,
        note="3c 按图候选（2026-12-21，CV0 性能复查）：run_page 只读本页 char_index／glyph_ocr 产物与本页字块图"
             "（`ctx.image` 缺图时惰性重生写的是本页的键）；一页的字块一次过 r5 网络（批的组成只取本页，串行并行一样）。"
             "模块级状态只有 `_PACK`（r5 网络、全字表向量包、异体族查询的按字记忆）与 `_FONT_EMB`（逐字体向量，按 (字, 字体表) 记忆），"
             "都是纯函数的缓存，加载后只读；不写缓存以外的东西、不写别的产物。warm_first：主进程先跑一页把向量包（约 10.2 万字×256）"
             "与网络载好，fork 后共享。任务库 12-17～21 串行 13 h、只用 0.99 核。"
             "三国志 14 共 87 页串行／4 进程产物 sha 逐页相同（`scripts/parallel_equivalence.py`），墙钟 260 s → 66 s，峰值常驻 1.3 GB。"),
    "char_decide": ParallelAudit(   # 原 seed_admit（2026-11-28 改名）
        mem_gb=2.0, warm_first=True,
        note="审查（2026-10-20）：run_page 不写事件／台账／人裁，只读；模块级缓存都按输入键记忆。"
             "修掉的：font_candidates._row_norms 按 id 缓存拿错矩阵（串行也随页序变）；图块缓存、"
             "绑定缓存、字体索引改原子写（并发读到半个文件会整页失败或静默为空）。"
             "前置：本批页的字块缓存已建好（`guji cache warm`），铁证会读别页的人裁刻例图；"
             "跑批期间不交人裁、不 `guji db sync`（串行同理）。warm_first：主进程先跑一页建好证人索引、"
             "人裁匹配器、绑定表，fork 后共享；Windows（spawn）各进程自建，单进程峰值约 2.1 GB。"
             "第四册 46 页串行／4 进程产物 sha 逐页相同，墙钟 82 s → 50 s，单进程峰值 2.1 GB；"
             "worker 里 cv2.setNumThreads 置空（cnn_candidates 模块顶层调它，fork 子进程里卡死过），"
             "fork 前 `SeedAdmitStep.parallel_warm` 预建证人索引与铁证匹配器（先跑一页建不全）（2026-10-20）。"
             "内存登记 3.0 → 2.0 GB（2026-10-20 晚）：每步一个子进程后 vol06 主进程峰值 1.95 GB，主进程加 3 个 worker "
             "合计 PSS 3.3 GB（fork 共享页）；按 3.0 算，15 GB 的机器只开得出 3 个进程，CPU 利用率 51%。"
             "开了 shadow_veto 的册：影子模型的 OpenMP 要在 worker 里压线程（`engine._pin_threads`），不压时 vol09 每页约 700 s"
             "（2026-10-21；vol09 20 页串行／4 进程产物逐页相同）。"),
    "table_chars": ParallelAudit(
        mem_gb=1.0,
        note="表格格内切字（2026-12-29）：run_page 只读本页原图与本页、前后各 `borrow` 页的 border_detect_gate_manifest（`table_grid`，别的步早写好的），写的只有本页键的字块图"
             "（`cache.put` 原子写）；模块级状态只有判官、小字形库、连写计数、异体表的 lru_cache（`one_char`、`reader`、`read_order`），"
             "加载后只读，每个 worker 各载一份；一格一批、不跨页。史記 13 冊 5 页串行／4 进程产物文件逐字节相同，单进程峰值 0.77 GB（2026-12-29）。"),
}


def warm(step, ctx) -> None:
    """fork 前在主进程预建这一步的进程级缓存：Step 有 `parallel_warm(ctx)` 就调（写在 Step 上，
    因为 core 不许 import steps）。「先跑一页」建不全——懒加载的缓存第一页可能碰不到，worker 又各自
    重建（seed_admit 的证人索引就是）。只管提速，出错就跳过、不影响结果。"""
    f = getattr(step, "parallel_warm", None)
    if f is None:
        return
    try:
        f(ctx)
    except Exception:  # noqa: BLE001 —— 预热只管提速
        pass


def warm_first(step) -> bool:
    a = AUDITED.get(step.spec.id)
    return bool(a and a.warm_first)


def is_parallel_safe(step, params=None) -> bool:
    """`params` 是这一步本次的参数；给了就按登记的 `serial_when` 检查开关。"""
    if step.spec.parallel_safe:
        return True
    a = AUDITED.get(step.spec.id)
    if a is None:
        return False
    return not (params is not None and any(getattr(params, k, False) for k in a.serial_when))


def available_memory_gb() -> float | None:
    """本机此刻可用内存（GB）；取不到返回 None（不按内存压进程数）。"""
    try:
        if os.name == "nt":
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = _MS()
            ms.dwLength = ctypes.sizeof(_MS)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return None
            return ms.ullAvailPhys / (1 << 30)
        host = None
        with open("/proc/meminfo", encoding="ascii") as f:
            for ln in f:
                if ln.startswith("MemAvailable:"):
                    host = int(ln.split()[1]) / (1 << 20)
                    break
        cg = _cgroup_headroom_gb()
        if host is None:
            return cg
        return host if cg is None else min(host, cg)
    except Exception:  # noqa: BLE001 —— 只是限流参考，取不到就不限
        return None


def _cgroup_headroom_gb(root: str = "") -> float | None:
    """容器（cgroup v2／v1）内存上限减已用（不算可回收的页缓存），GB；没设上限或读不到返回 None。
    云容器里 /proc/meminfo 报的是整机，进程却按 cgroup 上限被 OOM 杀。"""
    def _read(p):
        try:
            with open(p, encoding="ascii") as f:
                return f.read().strip()
        except OSError:
            return None
    pairs = [(root + "/sys/fs/cgroup/memory.max", root + "/sys/fs/cgroup/memory.current")]
    try:
        with open(root + "/proc/self/cgroup", encoding="utf-8") as f:
            for ln in f:
                parts = ln.strip().split(":", 2)
                if len(parts) == 3 and "memory" in parts[1].split(","):
                    d = root + "/sys/fs/cgroup/memory" + parts[2]
                    pairs.append((d + "/memory.limit_in_bytes", d + "/memory.usage_in_bytes"))
                elif len(parts) == 3 and parts[0] == "0" and parts[2] not in ("", "/"):
                    d = root + "/sys/fs/cgroup" + parts[2]
                    pairs.insert(0, (d + "/memory.max", d + "/memory.current"))
    except OSError:
        pass
    for lim_p, use_p in pairs:
        lim, use = _read(lim_p), _read(use_p)
        if not lim or not use or lim == "max" or not lim.isdigit() or not use.isdigit():
            continue
        lim_i = int(lim)
        if lim_i >= 1 << 60:                       # v1 没设上限时是个极大值
            continue
        cache = 0
        for ln in (_read(lim_p.rsplit("/", 1)[0] + "/memory.stat") or "").splitlines():
            k, _, v = ln.partition(" ")
            if k in ("file", "total_cache") and v.isdigit():   # v2：file；v1：total_cache
                cache = int(v)
                break
        return max(0, lim_i - max(0, int(use) - cache)) / (1 << 30)
    return None


def effective_jobs(step, jobs: int, params=None) -> tuple[int, str | None]:
    """(这一步实际用几个进程, 被压下来的原因或 None)。

    上限三条取最小：调用方给的 `jobs`、页数之外的 CPU 数、可用内存 ÷ 单 worker 峰值。
    主进程自己也占着内存（产物落盘、manifest），留一个 worker 的量给它。"""
    if jobs <= 1:
        return 1, None
    n = min(jobs, os.cpu_count() or jobs)
    why = None
    if n < jobs:
        why = f"CPU 只有 {n} 核"
    audit = AUDITED.get(step.spec.id)
    avail = available_memory_gb() if audit else None
    if audit and avail is not None:
        mem_gb = audit.mem_gb
        pv = getattr(params, "mem_gb", None)   # 书层参数（如 row_segment.mem_gb）优先于环境变量
        book_mem = float(pv) if isinstance(pv, (int, float)) and not isinstance(pv, bool) and pv > 0 else None
        # 大页书（全唐文约 4 GB）用环境变量调高，其余机器／书也可调低。只调大不调小，除非实测 peak_rss_mb：填太小会并行过多 OOM：GUJI_PARALLEL_MEM_GB_<STEP 大写>（单步）或 GUJI_PARALLEL_MEM_GB（所有步）。
        for key in (() if book_mem else (f"GUJI_PARALLEL_MEM_GB_{step.spec.id.upper()}", "GUJI_PARALLEL_MEM_GB")):
            try:
                v = float(os.environ.get(key, ""))
            except ValueError:
                continue
            if v > 0:
                mem_gb = v
                break
        if book_mem:
            mem_gb = book_mem
        by_mem = max(1, int(avail // mem_gb) - 1)
        if by_mem < n:
            n, why = by_mem, f"可用内存 {avail:.1f} GB，单进程约 {mem_gb:g} GB"
    return n, why


def worker_threads(jobs: int) -> int:
    """每个 worker 给 torch／BLAS 几个线程：核数平分，至少 1。
    不压的话 4 个 worker 各开 4 个线程，16 个线程抢 4 个核，比串行还慢。"""
    return max(1, (os.cpu_count() or 1) // max(1, jobs))


#: numpy／scipy 轮子自带的 OpenBLAS 的运行期线程数接口（符号名随打包方式变）。
_BLAS_SETTERS = ("scipy_openblas_set_num_threads64_", "scipy_openblas_set_num_threads",
                 "openblas_set_num_threads64_", "openblas_set_num_threads")


def set_blas_threads(n: int) -> int:
    """运行期把已加载的 OpenBLAS 线程池改成 `n`，返回改了几个库。

    环境变量 `OPENBLAS_NUM_THREADS` 只在库加载时读一次；fork 出的 worker 早已带着主进程
    加载好的 numpy，设变量不生效，只能调库自己的接口。不改的代价实测（第四册 8 页
    glyph_match 串行）：OpenBLAS 默认开满核，墙钟 45 s、CPU 147 s；1 线程墙钟 51 s、CPU 53 s，
    产物逐字节相同——多出来的两核多基本是线程空转。4 个 worker 各开满核时每页慢到 4 倍，
    页级并行整个白做。没装 threadpoolctl，自己找轮子里的 so，找不到就算了（只影响快慢）。"""
    import ctypes
    import glob
    import importlib.util
    done = 0
    for pkg in ("numpy", "scipy"):
        spec = importlib.util.find_spec(pkg)
        if spec is None or not spec.origin:
            continue
        pkg_dir = os.path.dirname(spec.origin)
        for lib in glob.glob(os.path.join(pkg_dir + ".libs", "*openblas*")) \
                + glob.glob(os.path.join(pkg_dir, ".libs", "*openblas*")):
            try:
                h = ctypes.CDLL(lib)
            except OSError:
                continue
            for name in _BLAS_SETTERS:
                fn = getattr(h, name, None)
                if fn is not None:
                    fn(ctypes.c_int(n))
                    done += 1
                    break
    return done
