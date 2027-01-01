"""Step5-d 整理本对齐：四路证据里的文本那一路。

**2026-10-18（sheldon 定）：Step5-c `ocr_candidates` 已删**，本步不再声明它为可选上游，
`run_page` 里 OCR 这一路恒为 None（等价于此前书级开关关着的行为）。下文提到 OCR 的
地方是历史说明；`slots_from_evidence` 等函数仍留着 `ocr` 参数（传 None），
`gold.v2_align` 等调用方照用。

## 从 `gold/v2_align.py` 挪出来的理由

对齐这个动作（v2 定字串 → 8-gram 锚到整理本 → `difflib` 过闸对齐）此前住在
`gold/v2_align.py` 里，身份是「金标生成器」。但它同时是**四路证据里的文本
那一路**——`match_ref`（库 × 整理本）、`match_replace`、`dual`（OCR × 整理本）
这些准入通道都要用它的结果，且是四路里唯一能与形状路凑成零同源双信号的一路
（`step5_step6_benchmark.md` 数字）。一个东西担两个身份，后果是它的产物没有
独立指纹与过期传播：`seed_admit` 要用 `align_char` 得绕道 import
`gold.v2_align` 里带下划线的私有函数、自己再算一遍对齐，`gold` 那边的产物
又完全不经过 Step 缓存/指纹体系。

归位之后：本 Step 产出逐字位 `{align_char, align_op, ref_run}`，与
`glyph_match`／`ocr_candidates` 平级；`seed_admit` 改读这个产物；
`gold.v2_align` 的金标派生也改读它（见该模块模块头），`GoldChar{shape,
reading, conversion, source}` 的两个身份（金标 vs 文本证据）从此分开。

## 2026-09-10 去掉对 Step6（`context_decision`）的依赖

此前锚定串优先取 `context_decision` 的定字，只在弃权位才退到库/OCR
top1（`slots_from_decision`，见下方旧版说明）。这让 Step5-d 名义上是
「Step5 四路证据之一」，实际却吃 Step6 的输出，`consumes` 也因此带上
`context_decision`，把它锁死在 `context_decide` 之后——四路本该互相独立、
并行收集证据，Step5-d 却不是。

改成 `slots_from_evidence`：**每个字位只在 `glyph_match` 与
`ocr_candidates` 之间取信度最高的候选**，不碰 Step6：

- `glyph_match` verdict 为 `same` 时用它的 `char`，信度＝`cov`（该档
  ≥0.996，几乎总赢）；
- 否则比较 `glyph_match.candidates[0]` 的 `(char, cov)` 与
  `ocr_candidates.topk[0]` 的 `(char, prob)`，取信度高的那个——两者量纲
  不同（cov 是 kNN 覆盖度，prob 是 OCR softmax），但都落在 [0,1]，这里
  只是拼锚定用的查询串、不是最终定字，量纲不严格对齐不影响锚定质量
  （见下方实测）。

实测 vol01 dev_set（12 页，`exp_align_anchor.py`）：换掉 Step6 依赖后
锚定 **12/12 全部成功**，与旧版（依赖 Step6）持平；p70（生僻字密集、
旧版曾整页锚不上的难页）这里同样能锚上——库/OCR 兜底本身已经够撑起
锚定串，不需要 Step6 的判断再垫一层。

## 编辑距离定位：实测跟现有 n-gram 投票打平，不换

评估过把锚定阶段整体换成「n-gram 投票选出候选簇 → 对候选窗口精确算编辑
距离、取距离最小的」。vol01 12 页实测两者都 12/12 锚定成功；3 页两法选的
偏移差 1 字，逐一验证互有胜负（无一方显著更准）。锚定环节本就只需要**先
用 n-gram 投票圈出几个候选窗口**，n-gram 索引建一次只要 0.12s（345K 字
语料，已缓存），不是全文暴力扫描，所以「先按卷分段减少计算量」在当前
两段式设计下也没有实质收益。综合考虑不引入新依赖（无编辑距离库）、不
增加复杂度，**保留现有 `anchor_page` n-gram 投票 + `difflib` 局部对齐**，
只换了喂给它的查询串来源。

## 指纹要带语料指纹

整理本换了，同一批字位的对齐结果就会变，而代码/参数/上游产物一个都没动——
与 `context_decide`／`glyph_match` 带语料/库指纹是一回事，见那两处模块头。

## 怎么锚（原样照抄，算法一行没改）

复用 `clustering/align_label.label_page`：定字串 → 8-gram 锚到整理本 →
`difflib` 对齐 → **采信闸**（`equal` 段全收；等长 `replace` 段要求段长 ≤3
且左右各有 ≥2 字的 `equal` 段贴身夹住，一侧 ≥2、另一侧 ≥1 即可）。

## 2026-09-22 replace 段加「库证据闸」（任务卡 T7；图像代价闸是负结果）

T7 原想把长度闸换成「图像代价闸」（字块 embedding 与整理本字模板的余弦 ⊕ IDS 距离）。
在四库两册 270 页、1,910 个等长 replace 位、513 条用户 confirm 上量（`scripts/eval_align_replace_gate.py`，
载体串只用 `glyph_match`、云端没装 OCR）：

| 闸 | 采信率 | 人裁错采 | 漏采 |
|---|---|---|---|
| 长度闸（现役） | 97.5% | 19/491 = 3.9% | 22/494 |
| 余弦 / 模板名次 / cos_top1 差，各档 | 96–100% | **19，一个都分不开** | 22 |
| 长度闸 ∧（异体 ∨ 库 cov < 0.996）——本闸 | 94.7% | **5/476 = 1.1%** | 23/494 |

余弦对均值模板普遍 ≥0.94、错采位的 cos_gold 反而常高于 cos_hyp，形近字对在全局相似度下
分不开（老负结果 g3g4 §核心）。真能分开的是**库证据**：19 个错采里 14 个是
「库以 cov ≥0.999 认下了这一格是 X，整理本给的既不是 X 也不是 X 的异体」——入/人、筍/笱、
艮/良、矩/炬、壁/璧、諭/論、日/曰、祟/崇、睽/暌、塵/麈……人裁全站在刻本这边。这是整理本
与刻本的**真实差异**（版本差 / 整理本错），不是对齐错位，不该拿整理本盖掉刻本。
剩 5 个是乱区里 len=2 段两头都对错位（思愚/汝、夏蔓/枝），载体错、gold 也错、人裁是第三个字，
库 cov 只有 0.93–0.95，任何闸都拦不住，只能靠 Step6 上下文。

于是 replace 位再过一道：`glyph_match` 对这一格的 cov ≥ `lib_cov_min`（0.996，与库 same 档
门槛同口径；0.995~0.999 之间数字一样）且库认的字与 gold 不是异体（`variants.are_variants`），
就不采信这一位。「异体」这一档必须放行：巳/已、郎/郞、宮/宫、寬/寛 这类库 cov 也 ≥0.999，
但整理本给的是正字，采信没错（人裁 66/66 全对）。
不限段长（只要夹住）在 8 个 4 字段上 8/8 对、0 错采，但样本太薄，长度闸照旧。

## 多证人合并：现状是什么（2026-09-27，任务书 D-多证人对齐策略）

`BookSpec.references` 的字段注释写着「`quality` 用于多证人不一致时加权，不是简单
多数」——**这是意愿，不是实现**。真正在跑的 `book_corpus()` 只有一行数：

    refs = load_book(book).references
    if refs and refs[0].get("file"): return corpus_path(refs[0]["file"])

只取**列表第 0 项**，从不看 `quality`。`align_ref` 全程只吃这一份 `corpus`，
`slots_from_evidence`/`label_page`/`lib_gate` 都只在这一份语料上跑。换句话说，
「多证人」目前只存在于 `books/<id>.yaml` 的注释与 `report/witness.py`（Step9-9.3
对勘用）里，**Step5-d 的锚定/放行这一路完全没有多证人合并**——`references` 列了
几家、哪家标 `best`，对 `align_ref` 的产出没有任何影响，唯一起作用的是「谁排第一个」。

Z5 全唐文 v003 实测正是这个原因：`references` 里 Kanripo 排第一（标 `best`）、
维基排第二（标 `mid`），"组合"跑出来的自动放行率／锚定率与"仅 Kanripo"逐字节
相同（65.76%／24.43%）；而"仅维基"反而更高（69.38%／36.64%）——因为 Kanripo
底本把刻本的「爲」统一录成「為」，这类系统性差异被 `difflib` 判成 `replace`，
拉低了整段 margin，而 `align_ref` 从来没机会用到维基那份更贴合刻本用字的证人。

`witness_strategy` 参数（见 `AlignRefParams`）把「归一再比」「多证人表决」接进来，
缺省仍是 `"legacy"`（行为与加这个参数之前逐字节相同）；三种策略的实测数字见
overview 仓 `进度/inbox/D-多证人/` 的 done 单。

## 2026-09-28 5-b 候选并入锚定载体（D 道，overview#126）

`rare_candidates`（Step5-b）此前下游一个都不读。借库书上库（像素）首位在难例上
只对 52%，5-b／CNN 首位对 94%（R 道 #86），锚定串因此错字连篇、8-gram 连续对上
的太少。`AlignRefParams.rare_topk > 0` 时，库判 `same` 以外的位，载体从「库首位」
换成「库候选 ∪ 5-b 前 k 名」RRF 融合首位（`rrf_carrier`，同分 5-b 赢）；`same` 位、
OCR 比较、锚定与采信闸一概不动。缺省 0 = 关：不读 5-b、不进指纹
（`StepSpec.optional_consumes_when`）、不进参数哈希。

实测（沙箱，k=5；`research/rare_downstream/`）：

| | 锚定页 | 待审率 |
|---|---|---|
| 全唐文 v006（借四庫库，86 页，`use_context:false`） | 61 → **72** | 38.7% → 28.6% |
| 四庫 vol03（107 页） | 101 → 101 | 3.72% → 3.75% |

v006 新锚上的 11 页照旧走现有通道放行；人裁难例里新放出 121 格，严格口径错 10 格：
8 格是 `match_margin` 放了整理本的「為」而刻本是「爲」（关开关时这条通道在已锚页上
同样放了 23 格「為」，是通道本身的字形问题，不是本改动引入的），2 格「乎/平」是库与
整理本都给「乎」、人裁「平」。vol03 上载体变化只让 128 格在 `match_ref`/`match_replace`
之间改名（equal↔replace），放出格与光盘版的字面差异 130 → 129。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, model_serializer

from ..clustering.align_eval import GRAM, WINDOW_PAD
from ..core.spec import StepSpec
from ..core.table_cols import is_table_col
from ..core.step import RunContext, Step, register_step
from ..core.workspace import corpus_path
from ..products.alt_id import alt_by_col, alt_id_of, alt_groups
from ..products.kinds.recog import AltDraft, AltMore, AlignRec, PageAlignRef, PageMatch, PageOcr, RefFillRec
from .decide import _opt, agree_unsure   # _opt：可选上游取产物，与 decide 同一份（2026-12-07 并掉重复）
from ..utils.jiazhu_order import sort_by_reading

# ⚠️ 走 `core.workspace.corpus_path`，不要再写死 "corpus/xxx.txt" 这种相对
# 路径字符串——那种写法靠进程 cwd 解析，在 cv 仓根下跑会读到仓内样本、在
# GUJI_WORKSPACE 下跑才读到工作区真语料。两份一度分叉 4680 行却完全无感知
# （2026-09-11 实锤，见 corpus_path 模块头）。
DEFAULT_CORPUS = str(corpus_path("zongmu_wenyuange_wikisource.txt"))


def book_corpus(book: str) -> str:
    """这册书的整理本语料路径：`books/<id>.yaml` 的 `references[0].file`。

    2026-09-15 加。此前几处直接用 `DEFAULT_CORPUS`（刻本链那份总目语料），
    换一本书就指向一个不存在的文件——北行日錄的生僻字面板因此整个 500，
    Step6 的 n-gram 也悄悄退化成「只有两份泛古籍语料」（`人` 比 `入` 常见，
    于是每个「入」都判成「人」）。查不到就退回 `DEFAULT_CORPUS`，行为不变。
    """
    try:
        from ..core.book import load_book
        refs = load_book(book).references
        if refs and refs[0].get("file"):
            from ..utils.ref_script import reference_path   # 简体整理本统一转繁（占比自动判，繁体本原路径不变）
            p = reference_path(refs[0])
            if Path(p).exists():
                return str(p)
    except Exception:
        pass
    return DEFAULT_CORPUS


def _with_book_corpus(p, ctx):
    """**已搬到 `core.step`**（2026-09-21），这里只转发，保持旧调用点可用。

    搬家的理由：原先它只在 `run_page` 里调，而 `Engine.fingerprint()` 拿到的是
    **没换过语料**的参数——两边算出不同的 `corpus_fingerprint`，于是 `align_ref` /
    `context_decide` 永远判过期、跑多少次都洗不掉。现在换语料发生在
    `RunContext.params_for()`，指纹与 run_page 必然拿到同一份。

    `AlignRefParams.corpus` 的缺省值是 `DEFAULT_CORPUS`（四庫總目那份语料），
    而参数是在**不知道是哪本书**的时候构造的（`StepSpec.params()` 不带 ctx），
    于是换一本书就拿总目语料去锚它——北行日錄实测 `book_corpus()` 指向
    `beixingrilu_jiaoduiben.txt`，而缺省指向工作区里根本不存在的
    `zongmu_wenyuange_wikisource.txt`。

    **只在「用的还是缺省值」时替换**：显式传了 `--params` 的照用不误。
    """
    from ..core.step import _with_book_corpus as _impl
    return _impl(p, ctx)


def slots_from_decision(dec, match=None, ocr=None
                       ) -> tuple[list[tuple[int, int, str, str]], dict]:
    """Step6 的 `context_decision`（+ 库/OCR 兜底）→ 金标要的 slots + 溯源表。

    **只给 `gold/v2_align.py` 用**——`GoldChar.shape`（刻本字形金标）要的是
    「管线当前认为这一位是什么字」这个事实本身，Step6 融合了上下文的判断
    天然比单纯库/OCR top1 更准，这里就该用它，跟 `align_ref` 锚定串要不要
    依赖 Step6 是两回事（`align_ref` 2026-09-10 改用 `slots_from_evidence`，
    见模块头）。这个函数留着不删，只是不再喂给锚定。

    ## 弃权位要用库/OCR 兜底填上，不能跳过（2026-09-04 改）

    原先只收**定了字**的位。理由当时是「弃权位没有假设可对齐」，但这恰好
    弄反了 `difflib` 的工作方式：对齐要的是一条**位位对应**的串，跳过一个
    位不会「留空」，而是把后面的字全部前移一格——弃权越多，错位越狠。

    实测代价极大：**p70 整页锚不上**（132 位只定出 72 个），而那页的文字
    在整理本里明明有（「繭紙朱題芸帙之名蟠屈鸞章」）。它是生僻字密集页，
    库里没样本、OCR 字表也不够，于是定字最少、最需要整理本帮忙的那些页，
    反而是最锚不上的——正好把整理本这路证据挡在了最该用它的地方。

    改成逐级兜底：**定字 → 库 kNN top1 → OCR top1**。兜底字只是**对齐载体**
    （`AlignedLabel.hyp`），最终 `align_char` 取的是整理本给的 `char`，
    所以兜底字错了也不会污染 `align_char`，最多让那一位落进 `replace` 段
    （本来就该分层读）。

    实测 vol01 dev_set：锚上的金标 **1619 → 1897 / 1933**（83.8% → 98.1%），
    p70 从 0 → 115。

    `match` / `ocr` 传 None 时退回旧行为（只收定字位）。
    """
    mmap = {r.id: r for cc in (match.columns if match else []) for r in cc.chars}
    omap = {r.id: r for cc in (ocr.columns if ocr else []) for r in cc.chars}

    def _fallback(rid: str) -> str | None:
        m = mmap.get(rid)
        if m and m.candidates:
            return m.candidates[0][0]
        o = omap.get(rid)
        if o and o.topk:
            return o.topk[0][0]
        return None

    slots: list[tuple[int, int, str, str]] = []
    meta: dict[tuple[int, int, str], str] = {}
    # 有 match 时以它为准列举字位——context_decision 可能整列缺席（弃权），
    # 那样按 dec 列举会把整列丢掉，锚定串又会错位。
    src = match if match is not None else dec
    dmap = {r.id: r for cc in dec.columns for r in cc.chars} if dec else {}
    for cc in sorted(src.columns, key=lambda c: c.col):
        if not cc.ok or is_table_col(cc.col):      # 表格列（≥1000000）无整理本行可对，不进对位
            continue
        # ⚠️ **按阅读顺序**，不是 (slot, sub)（2026-09-06 修，同 context_decide）。
        # 夹注 a/b 是两行小字，(slot, sub) 排出来交错成「兩採淮進鹽本政」，
        # 8-gram 锚不上、difflib 还会把邻近正文一起拖进 replace 段。
        for r in sort_by_reading(cc.chars):
            d = dmap.get(r.id)
            ch = (d.char if d and d.char else None)
            source = (d.source if d and d.char else "")
            if ch is None and (match is not None or ocr is not None):
                ch = _fallback(r.id)
                source = "fallback"
            if not ch:
                continue
            sub = r.sub or ""
            slots.append((cc.col, r.slot, sub, ch))
            meta[(cc.col, r.slot, sub)] = source
    return slots, meta


def rare_topk_map(rare, k: int) -> dict[str, list[str]]:
    """`rare_candidates`（Step5-b）产物 → {字位 id: 前 k 个候选字（按 5-b 融合名次，去重）}。

    **只用名次、不用分数**：5-b 候选的 `score` 按来源各是各的量纲（`emb` 是余弦
    ~0.99、`cnn` 分类头是概率、字体模板又是另一种），同一张列表里不可比，只有
    融合后的先后顺序有意义（`clustering.rare_panel.rare_for_batch`）。
    `rare` 为 None 或 `k <= 0` → 空表（下游按「这一路没有」跑）。
    """
    if rare is None or k <= 0:
        return {}
    out: dict[str, list[str]] = {}
    for cc in rare.columns:
        for r in cc.chars:
            seen: list[str] = []
            for c in r.candidates:
                if c.char and c.char not in seen:
                    seen.append(c.char)
                if len(seen) >= k:
                    break
            if seen:
                out[r.id] = seen
    return out


def cand_topk_map(cand, k: int) -> dict[str, list[str]]:
    """3c `glyph_candidate` 产物（`PageCand`）→ {字位 id: 前 k 个候选字（按余弦名次，去重）}。

    与 `rare_topk_map` 同返回形状，**只取名次、不取分数**（A7，2026-11-28：第四步读口改读 3c，缺省关）。
    `cand` 为 None 或 `k <= 0` → 空表；`ran=False` 的格没有候选，不进表。
    """
    if cand is None or k <= 0:
        return {}
    out: dict[str, list[str]] = {}
    for cc in cand.columns:
        for r in cc.chars:
            if not r.ran:
                continue            # 图读不出的格：没有这一路（与缺格同），不当空候选
            seen: list[str] = []
            for it in r.cands:
                c = it[0] if it else None
                if c and c not in seen:
                    seen.append(c)
                if len(seen) >= k:
                    break
            if seen:
                out[r.id] = seen
    return out


def topk_src_map(ctx, page: int, k: int, read_3c: bool) -> dict[str, list[str]]:
    """第四步各读口取「按图前 k 名」的统一入口：`read_3c` 关＝读 5-b `rare_candidates`（旧，缺省，逐字节同）；
    开＝读 3c `glyph_candidate`。"""
    if read_3c:
        return cand_topk_map(_opt(ctx, "glyph_candidate", page), k)
    return rare_topk_map(_opt(ctx, "rare_candidates", page), k)


def rrf_carrier(pixel: list, cnn: list[str], k: int = 60) -> str | None:
    """库候选（`[(字, cov), …]`，按 cov 降序）与 5-b 候选（按名次）做 RRF 取首位。
    同分时 5-b 名次靠前的赢（R 道实测借库书上 CNN 首位几乎严格优于像素首位）。
    同一口径见 `review.borrow_first.rrf_fuse`；这里只要首位字，不引那个模块（它带
    库原型索引与 torch 依赖）。"""
    rp: dict[str, int] = {}
    for i, (ch, _s) in enumerate(pixel or []):
        rp.setdefault(ch, i + 1)
    rc: dict[str, int] = {}
    for i, ch in enumerate(cnn or []):
        rc.setdefault(ch, i + 1)
    if not rp and not rc:
        return None
    big = 10 ** 6

    def score(ch: str) -> float:
        return (1.0 / (k + rp[ch]) if ch in rp else 0.0) + (1.0 / (k + rc[ch]) if ch in rc else 0.0)
    return min((*rp, *rc), key=lambda ch: (-score(ch), rc.get(ch, big), rp.get(ch, big)))


def carrier_fn(match, ocr, rare: dict[str, list[str]] | None = None):
    """字位 id → 锚定载体字（`slots_from_evidence` 的逐位取字规则，单独拿出来给
    坐标对位 `align_ref_coord` 复用；规则见 `slots_from_evidence` 文档字符串）。"""
    mmap = {r.id: r for cc in (match.columns if match else []) for r in cc.chars}
    omap = {r.id: r for cc in (ocr.columns if ocr else []) for r in cc.chars}
    rare = rare or {}

    def _best(rid: str) -> str | None:
        m = mmap.get(rid)
        # 5a 共识升档的 same（via="consensus:<n>"）不当锚定载体的 same：按候选首位走（2026-12-22 CV4，GUJI-800；
        # 殿本 vol02 全册／全唐文 005 与史記 01 各 14 页关掉共识升档，4a 产物逐页相同）。attach_coord 的 `same` 早就这样过滤。
        if m and m.verdict == "same" and m.char and not str(getattr(m, "via", None) or "").startswith("consensus"):
            return m.char
        ch, conf = None, -1.0
        if m and m.candidates:
            ch, conf = m.candidates[0][0], m.candidates[0][1]
        rc = rare.get(rid)
        if rc:
            ch = rrf_carrier(list(m.candidates) if m else [], rc)
        o = omap.get(rid)
        if o and o.topk and o.topk[0][1] > conf:
            ch = o.topk[0][0]
        return ch
    return _best


def slots_from_evidence(match, ocr, rare: dict[str, list[str]] | None = None
                        ) -> list[tuple[int, int, str, str]]:
    """`glyph_match` + `ocr_candidates`（+ 可选 `rare_candidates`）→ 对齐要的 slots，不碰 Step6。

    每个字位取两路里信度最高的候选当锚定载体，见模块头「2026-09-10」一节。
    `match` 与 `ocr` 都缺席的字位没有任何候选，跳过（不占位）——这与旧版
    「候选都没有就丢」的口径一致，跳过的位会让后面的字位在锚定串里前移，
    但两路证据都空的位极少见（vol01 dev_set 实测 0 例，见模块头实测数字）。

    `rare`（`rare_topk_map` 的输出，`AlignRefParams.rare_topk` 开了才给）：库判
    `same` 以外的位，库那一路的首选换成「库候选 ∪ 5-b 前 k 名」RRF 融合的首位
    （`rrf_carrier`），OCR 比较照旧。见模块头「2026-09-28 5-b 候选并入锚定载体」。
    `rare` 为空时与加这个参数之前逐位相同。
    """
    _best = carrier_fn(match, ocr, rare)

    slots: list[tuple[int, int, str, str]] = []
    src = match if match is not None else ocr
    if src is None:
        return slots
    for cc in sorted(src.columns, key=lambda c: c.col):
        if not cc.ok or is_table_col(cc.col):      # 表格列（≥1000000）无整理本行可对，不进对位
            continue
        # ⚠️ **按阅读顺序**，不是 (slot, sub)（2026-09-06 修，同 context_decide）。
        # 夹注 a/b 是两行小字，(slot, sub) 排出来交错成「兩採淮進鹽本政」，
        # 8-gram 锚不上、difflib 还会把邻近正文一起拖进 replace 段。
        for r in sort_by_reading(cc.chars):
            ch = _best(r.id)
            if not ch:
                continue
            slots.append((cc.col, r.slot, r.sub or "", ch))
    return slots


#: 补登 `variant_graph_fingerprint` 当时（cv dev 2026-12-01）`config/variants/variants.json` 的指纹。
#: 参数里的值等于它就不进 dump（已有产物逐位不变）；**不随文件改**——改了基线，开着 lib_gate 的书全判过期。
#: `tests/decide/test_align_ref_variant_graph_fp.py` 守着：基线＝补登当时的现算值（文件改了该测试会提示，改测试里的「现值」而不是这里）。
VARIANT_GRAPH_BASELINE = "4084cbde2ad67187"


class AlignRefParams(BaseModel):
    #: 整理本（参校文本）语料文件路径；路径不进指纹，内容由 `corpus_fingerprint` 把关。
    corpus: str = DEFAULT_CORPUS
    corpus_fingerprint: str = ""
    """整理本指纹，留空自动填——理由同 `context_decide` 的语料指纹。"""
    lib_cov_min: float = 0.996
    """库证据闸的 cov 门槛，与 `glyph_match` same 档同口径。"""
    witness_strategy: str = "legacy"
    """多证人合并策略（2026-09-27，任务书 D-多证人对齐策略；见模块头「多证人合并」一节）：

    - ``"legacy"``（默认，开关缺省关）：`book_corpus()` 只取 `references[0]`——
      **不管 quality 标签，只看列表里排第几个**。这是现状，也是 Z5 全唐文实测
      「Kanripo(best)+维基(mid) 组合」与「仅 Kanripo」逐字节相同的根源：维基那份
      从没被读过，`references` 列表顺序偶然与 quality 排序一致时才不出事。
    - ``"normalize"``：只用一家证人（按 `quality` 排序取最高的，不再依赖列表顺序），
      但锚定/对齐前先过异体字语义表归一（`VariantMap.normalize_text`）——
      「爲/為」这类系统性版本差不再被判成 `replace`，取字仍是证人原文的字形
      （归一只影响判等/判异，不影响最终写进 `align_char` 的字）。
    - ``"majority_vote"``：`references` 每家证人各自跑一次锚定 + `difflib`
      （原始字形比较，不歸一），逐字位在锚定成功的证人里按 `accuracy` 加权
      多数表决；只有一家覆盖的字位直接用它，别的证人在这一位缺席不算票。
    """
    ref2_fingerprint: str = ""
    """备用参校本（册配置 `references[1:]` 里非 `use: fill` 的各本）的文件指纹（CV4 2026-12-24，朱楓林集册2 p35）：册里有备用参校本时由
    `params_hooks._with_ref2_fingerprint` 自动填，非空才在**主参校本整页锚不上**（8-gram 零命中／票数不够，且没页钉位、几条兜底都没救回）时，
    按 `references` 顺序换下一本重锚。通用、各书缺省生效，没有备用参校本的册保持空串（不进参数 dump、`params_hash` 不变）。
    采信闸同主本（`label_page`：equal 全收、等长 replace 被夹住且 ≤`replace_max_len`），另要 equal 字占载体串 ≥`REF2_MIN_EQUAL_FRAC`（防锚错页）；
    产出的 `AlignRec.src="ref2"`、`PageAlignRef.anchor_via="ref2"`；下游按转繁字位同等对待（`seed_admit.ref_conv_hold`：要字形库首位＝该字才放，
    备用本不能单独决定字形）。"""
    ref2_fill_gaps: bool = True
    """备用参校本补空（CV4 2026-12-24，朱楓林集册2 p62:4）：主参校本整页锚上了、但某些格没有参校字（主本整句缺／文不同），
    再用备用参校本（同 `ref2_fingerprint` 那组）把本页重锚一遍，**只给主本没有对位字的格补字**（`AlignRec.src="ref2"`）。
    采信闸：备用本整页要锚上、equal ≥`REF2_MIN_EQUAL_FRAC`，且两本在**都有字的格**上同字率 ≥`REF2_FILL_AGREE`（防锚错；比同字时同义异体算同字，补进来的仍是备用本原字）。缺省**开**（2026-12-24 起；只对册里配了备用参校本的书起作用——`ref2_fingerprint` 为空时整个不进参数 dump，没有备用本的书参数哈希不变；有备用本的书哈希变，align_ref 起过期）。
    只多给参校字，放行照旧要字形库首位同意（`ref_conv_hold`、`lib_gate`）；补来的字有登记异体伴字一律退待审。"""
    fill_fingerprint: str = ""
    """补缺本（册配置 `references[].use: fill`，GUJI-778）的文件指纹：册里有补缺本时由
    `core/step.py::_with_fill_fingerprint` 自动填，非空才在主参校本缺字位上找补缺字（`PageAlignRef.ref_fill`）。
    空＝不补（缺省，不进参数 dump，没配补缺本的册 `params_hash` 不变）。"""
    witness_fingerprint: str = ""
    """多证人策略用的证人文件指纹，`witness_strategy != "legacy"` 才填——
    legacy 只有单一 `corpus`，继续用 `corpus_fingerprint`。留空自动填，见
    `core/step.py::_with_witness_fingerprint`（同 `corpus_fingerprint` 的道理：
    `model_post_init` 造实例时不知道是哪本书，只能留空，`params_for` 里补）。"""

    uncontested_relax: bool = False
    """低票兜底（2026-09-27，任务卡 D-align_ref锚定召回-全唐文）：`label_page`
    走正常 n-gram 投票锚不上时，只在**没有任何竞争簇**（真实 runner_up == 0，
    不是 `anchor_page_diag` 早退时的占位 0——它在 `n_votes < MIN_VOTES` 就直接
    返回，从没算过真正的次高票簇）的前提下，改用候选窗口的 difflib 命中率
    兜底：命中率达标就仍然收下这个锚点，字符级仍过 `align_label.label_page`
    同一套 `replace_len_gate`（段长 ≤3 且被 equal 夹住），不会因为兜底而放松
    单字采信。

    ## 根因：v006 实测证明这类失败多是「连续 8 字全对太难」，不是「套语碰撞」

    整理 Z15（cross `整理Z15-align_ref套语文体`）报告全唐文 v006 16-18 页正文
    锚不住，**猜测**是诏令/制书体裁骈俪套语多、同一 8-gram 在语料里多处命中、
    票被摊薄（"套语碰撞"）。本卡在 v006 全书 86 页上实测（`glyph-db rebuild
    --store <四庫真库>` 借四庫库、Kanripo 语料，见
    `research/align_anchor_recall/diagnose_v006.py`）：14 个
    「最高票簇 1-4 票，低于绝对下限 5」失败页里，**12 个 `avg_hits_per_hit_gram`
    ≈1、`n_clusters`==1**（唯一命中的极少数 8-gram 各自在语料里只出现一次，
    彼此又聚成同一个偏移簇，没有第二个候选位置）——这与"套语碰撞"的特征
    （同一 8-gram 到处出现、多个候选簇势均力敌）正相反：**多数 8-gram 根本
    没命中任何位置**（如 p16 171 个 gram 只有 2 个命中、p30 169 个只有 1 个），
    是刻本侧字串本身噪声大（借四庫库对全唐文这类新书字形覆盖不足，逐字位
    top1 常错），连续 8 字全部对上本来就难，不是内容被别处摊薄。10 个候选页
    (p3/4/6/11/16/30/36/38/54/64) 目视核对候选窗口与整理本，字面逐句连贯、
    差异全是形近字混淆（今/令、泰/秦、玉/王、流/涼……），确认是正确锚点；
    另外 2 个「1-4 票」页（p2/61）与 1 个「占比/优势不达标」页（p67）**真的有
    竞争簇**（`runner_up` 分别 1/1/8），本判据的 `runner_up == 0` 闸天然把它们
    挡在外面，不会误收。v006 实测：67/86 → 77/86（新增 10 页），旧锚定页
    （offset 已确定的那部分）逐页不变——见 done 单核验数字。

    只对 `witness_strategy == "legacy"` 生效；多证人路径另有自己的失败报告，
    不叠加这条（保持两条路径互不纠缠，同 `witness_strategy` 模块头的原则）。
    默认关，不改变现有行为。
    
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""
    uncontested_min_votes: int = 1
    """低票兜底生效的最低票数——低于它（即真的一票命中都没有）不兜底，
    防止把候选太少/语料未命中的页也拉进来（那类页应该继续报「候选太少」/
    「一个 n-gram 都没命中」，不该被这条参数掩盖）。"""
    uncontested_min_equal_frac: float = 0.5
    """低票兜底的候选窗口 difflib 命中率门槛。v006 实测：10 个确认应收的
    低票页命中率落在 0.58~0.82；门槛设在明显低于这个区间的 0.5，留安全边界。
    未观测到假阳性样本落进 [0.5, 0.58) 这一段，样本量不大，口径偏保守。"""

    anchor_neighbor: int = 0
    """未锚定页借邻页外推（2026-12-09，CV4，全上古文 SGW 请求：整页 8-gram 0～4 票、凑不够 5 票的页，004 册 41/123 页）。
    **0＝关（缺省，不进参数哈希）**；N>0＝向前后各最多找 N 页、用已按常规 8-gram 锚上的邻页定位。

    做法：本页常规锚定、`uncontested_relax` 都没救回来、又没有页钉位时，取前后最近的已锚邻页（8-gram 常规判据过线的），
    按页序把中间各页的载体串字数累加，外推出本页在整理本里的起点（前后都有邻页则两头各推一个，相差超过
    `neighbor_max_spread` 就弃权）；再在预测点上下几十字里按 difflib 命中数搜最佳起点，命中率不到 `neighbor_min_frac`、
    或载体串不足 `neighbor_min_len` 字（近空白叶）都不收。收下后字符级仍走 `label_page` 同一套采信闸
    （equal 全收，等长 replace 要被 equal 夹住）与库证据闸，**没有放松任何单字采信**；放行与否仍由后面的库证据／上下文定。
    004 册实测：预测与实际起点相差中位 2.7 字；真页命中率 ≥0.47（中位 0.68），把预测点随机挪 200～6000 字的对照命中率 ≤0.17。
    只对 `witness_strategy == "legacy"` 生效。邻页的 glyph_match 不进本页指纹（同 `coord_neighbor`）。"""
    neighbor_min_frac: float = 0.35
    """`anchor_neighbor` 的命中率门槛：外推起点上 difflib 命中字数／载体串字数。真页下限 0.47，随机对照上限 0.17。"""
    neighbor_min_len: int = 100
    """`anchor_neighbor` 的载体串最短字数（近空白叶、卷末残页读字太少，命中率不可信）。"""
    neighbor_max_spread: int = 40
    """前后两个邻页各自外推的起点相差超过这么多字就弃权（页间缺叶、插页、卷界文本不连续的迹象）。"""


    gap_noref_ratio: int = 3
    """`gap_noref`：参校窗口字数 ≤ 载体格数／该值才算参校没有这段。"""
    fixed_lines: bool = False
    """卷首固定署名行当对位参照（2026-12-22，CV4，全上古文每卷首的「烏程嚴可均校輯」，001 约 4 行、002 4 行、004 7 行，参校本没有这行、读字又差——烏被读成鳥／焉／馬、輯读成輻／韓）：
    `config/dicts/fixed_lines.txt` 列了固定文字；某列列首 len(句) 个正文格读字与它按位置对上 ≥`fixed_line_min_same`、且这几格一个对位字都没有 → 这几格的对位字写成固定文字该位的字
    （op 对上＝equal、对不上＝replace，`src=fixed_line`），跟整理本的通道照常过库形验证，读字错的格因 replace 留审、不放。不是「无整理本」：不转 ref_none_solo，不多放文意通道。
    **缺省关**（CV0 12-22 定：属放宽——001/002/004 14 行 98 格 84 格审→放、12 格改字，单列一批；96 格核对页用户全部点过、零错后再定开不开）：关时不进参数 dump，写 true 才进。没有表里文字的册逐字节不变。"""
    fixed_line_min_same: int = 4
    """`fixed_lines`：列首读字与固定文字按位置至少对上几个。"""
    gap_anchor_min: int = 4
    """`gap_hint`：缺口区两侧贴身 equal 至少几字才信位置对应（页首／页尾缺口只看靠页内的一侧：页首载体格数＝窗口首锚前字数、页尾载体格数＝最后一个锚到参校块末的字数才给，12-24 起）。"""
    gap_max_len: int = 80
    """`gap_hint`：缺口区载体侧最长几格（再长多半是整页错位，不给）。"""

    page_fill: int = 0
    """页级补位（2026-12-10，CV4，全唐文 044–120 无参校格；做法见 `align_ref_fill` 模块头）。**0＝关（缺省，不进参数哈希）**；1＝开。
    文本对位与坐标对位都没给字的格所在的列，在本页半叶（页钉位或常规 8-gram 偏移）前后几行里按整列 difflib 挑最像的一行补字，
    补回的字写进 `chars`（`src=page_fill`）并出 `cell_ref_kind`；采信闸同 `label_page`；不单独构成放行。
    2＝整半叶文字流对位（2026-12-17，GUJI-794，CV2 原型 → CV0）：不按列挑行，把本页全部格按阅读顺序连成一串、
    半叶逐列本连成一条文字流做全局对齐，整理本分行与书影不一致（一列跨两行、差一格）也配得上；
    邻格严格相同 ≥ `flow_min_same` 格才收、整半叶严格相同格数不到参校字数一半整页不认，输出口径同 1（等字进 `chars`，`src=page_flow`；其余只记 `ref_hint`／`cell_ref_kind`）。
    3＝补缺本文字流（2026-12-17，KX 第 3 册 ref_gap；做法见 `align_ref_fill.fill_witness`）：只用册配置里 `use: fill` 的补缺本
    （形态 text，不分行），对本页没有参校字的格按补缺本读法补字：等字进 `chars`（`src=page_fill:<补缺本 label>`），不等的只记 `ref_hint`／`cell_ref_kind`；
    邻格门槛同 2（`flow_min_same`／`flow_window`）；补缺本读到私用码／缺字占位的位不补。没配补缺本时什么也不做。"""
    fill_second_opinion: bool = False
    """`page_fill: 3` 的子开关（2026-12-20，GUJI-797，KX 第 3 册）。**False＝关（缺省，不进参数哈希）**。开着时，主参校本**有字**的格，补缺本读法
    字面不同（采信闸同 `page_fill: 3` 对不等读法的口径）就写进 `ref_fill`（`PageAlignRef.ref_fill`，点校候选）。只作候选：不动 `chars`／`coord`／`ref_hint`／
    `cell_ref_kind`，准入不读 `ref_fill`，放行集合不变（不用 `ref_hint`：`ref_hint_dissent` 会拦正文格放行）。做法见 `align_ref_fill.second_opinion`。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】page_fill:3 的子开关（page_fill 缺省 0，KX 康熙字典书级）；page_fill 不开它就无意义"""
    flow_min_same: int = 3
    """`page_fill: 2｜3`：格前后各 `flow_window` 格里机器字＝参校字（严格相同）至少几格，这一格的对位才认（CV2 原型口径）。"""
    flow_window: int = 3
    """`page_fill: 2｜3`：算邻格一致度时前后各看几格。"""
    fill_min_ratio: float = 0.6
    """`page_fill`：整列与参校行的 difflib 相似度下限。"""
    fill_margin: float = 0.08
    """`page_fill`／`title_whole_match`：第一名领先第二名的最小差。"""
    fill_prior: float = 0.03
    """`page_fill`：按列序预期的那一行相似度加分（逐列本第 c 列通常是半叶第 c 行）。"""
    fill_line_pad: int = 1
    """`page_fill`：半叶前后各多看几行。"""
    fill_min_gap: int = 1
    """`page_fill`：一列里至少几格缺参校字才补。"""
    title_whole_match: int = 0
    """目录／篇题页整串匹配（2026-12-10）：只对册配置声明 `none` 的页，整列载体串在整个语料里找行。**0＝关（缺省，不进参数哈希）**。"""
    title_min_len: int = 4
    title_min_ratio: float = 0.85
    title_max_hits: int = 20

    rare_topk: int = 0
    """5-b 生僻字候选并入锚定载体（2026-09-28，D 道 overview#126）：取 `rare_candidates`
    前几名。**0 = 关（缺省）**——不读 5-b、不进指纹（`optional_consumes_when`）、
    也不进参数哈希（见 `_drop_off_rare`），四庫等书产物与加这个字段之前逐字节相同。
    书 yaml `params: {align_ref: {rare_topk: 5}}` 打开。实测见模块头同日一节。"""

    read_3c: bool = False
    """`rare_topk > 0` 时「按图前几名」改读 3c `glyph_candidate`（余弦名次）而不是 5-b `rare_candidates`（A7，2026-11-28）。
    **缺省关、关时不进参数 dump**，产物逐字节同。开时 5-b 不再进指纹，3c 进。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】改读 3c 候选（余弦）而非 5-b：3c 余弦跨书差 0.03，阈值要按书重标（CV3 11-28）；是读口迁移不是修复，等 3c 全书落地与 QTW lead_5b 重标"""

    @property
    def rare_5b_on(self) -> bool:
        """给 `optional_consumes_when` 用：读 5-b 的开关（`rare_topk` 开且没改读 3c）。"""
        return bool(self.rare_topk) and not self.read_3c

    @property
    def cand_3c_on(self) -> bool:
        """给 `optional_consumes_when` 用：读 3c 的开关。"""
        return bool(self.rare_topk) and self.read_3c

    @property
    def fuzzy_3c_on(self) -> bool:
        """给 `optional_consumes_when` 用：`fuzzy_replace` 开着就读 3c 前 `fuzzy_topk` 名当配对候选（`_fuzzy_fill`），要进指纹、要排在 3c 之后。"""
        return bool(self.fuzzy_replace)

    coord: str = "auto"
    """按坐标对位（2026-09-28，D 道 overview#195；见 `steps/align_ref_coord` 模块头）。

    - ``"auto"``（缺省）：整理本是**逐列分行**的才做——书 yaml `references[0]` 标了
      `form: column`，或语料本身 ≥95% 的非空行字位数不超过每列格数
      （`chars_per_line`，+1 容抬头）。四庫光盘版满足（一行 = 刻本一列），北行日錄
      校對本、全唐文这类整段录入的整理本不满足，自动不做。
    - ``"on"`` / ``"off"``：强制。

    结果另记在 `PageAlignRef.coord`，**不改现役 `chars`、不进任何准入通道**。"""


    coord_title_formula: str = "^欽定四庫全書總目[卷巻][〇一二三四五六七八九十百]+$"
    """卷首题列的定式（2026-10-28，A31 印章遮挡卡 via=none 39 页）：本列坐标字连起来整串合这个式子，
    与现役对位的孤立弱冲突（`COORD_WEAK_RUN` 以内的单字匹配）就不再退回整列（见 `_coord_conflict`）。
    起因：卷首叶大印压着题列，现役 difflib 在乱码载体里零星对上「欽／定／四／庫」这类满书都是的字，
    位置却错一两格；坐标对位按格位配的整串对，却被这一两格冲突整列退回，10 列 87 格没有默认字。
    题列自成一列，不会有「整理本分行错一位」。空串＝关。"""

    page_pins: str = ""
    """页钉位（2026-10-28，GUJI-750 史记文渊阁）：整理本文件所在目录里的一份 `jsonl`，每行
    `{"book": 册 id, "page": 页号, "head": "<逐列本 #@ 半叶头文字>"}`，把**我们的页与整理本的半叶一一钉死**。
    刻本页与参校本半叶的对应本来就是确定的（影印页号＋拆页表＋列序），不必靠识别结果去猜：
    手写本冷启动时字形库认不了字，载体串全是乱码，8-gram 锚不上（册01 143 页只锚上 15 页）。
    钉了的页：现役对位直接以半叶起点为窗口起点（不投票），坐标对位的列→行也按半叶头定
    （第 c 列对半叶头后第 c−1 行），不走 `_locate`。没钉的页、钉了但半叶头在整理本里找不到的页，
    行为与不配这一项逐字节相同。空串＝关。
    钉位只决定「对哪一段整理本」，对上之后的采信闸（等长 replace 的夹住条件、库证据闸、坐标列的
    几何检查与 `_coord_conflict`）一概照旧。"""
    page_pins_fingerprint: str = ""
    """钉位文件指纹，`page_pins` 非空才填；留空自动填（同 `corpus_fingerprint`）。"""
    variant_graph_fingerprint: str = ""
    """自动填：关系层 `config/variants/variants.json` 的内容指纹（算法同 `SeedAdmitParams.variant_graph_fingerprint`），
    `lib_gate` 开着才填——库证据闸 `lib_gate` 用 `variants.are_variants` 判「库认的字与 gold 是不是异体」，此前指纹盯不到这份文件
    （hanzi 分块设计 7.6／7.7，CV0 2026-12-01）。与 `VARIANT_GRAPH_BASELINE`（补登当时的值）相同就不进参数 dump，
    所以补登这一次各书 0 步过期；以后 variants.json 改了才进指纹、align_ref 起判过期。基线是常量，不随文件改。"""
    pin_min_equal_frac: float = 0.15
    """钉位后现役对位 `equal` 字数占载体串的比例低于这个，判「钉了也对不上」（版式不是满行的
    表页、考證页、半叶头钉错），退回未锚定、note 写明；不拿一个对不上的窗口硬出标签。"""

    coord_col_shift: bool = True
    """整页错一列时照图挪过来对（2027-01-01，SCADA 三史，同 `row_segment.layout_col_check`）：≥ `COORD_SHIFT_ADOPT_COLS` 列的字
    一致说该对整理本隔壁一行，就按挪过的行对位，note 记「整页错一列」；钉位的 `row_offset` 换图后过期的也这样核。
    此前整页各列全退回、没有整理本可用。票数不够的仍旧整页退回。缺省开、不进指纹（只有原先整页退回的页会变）；写 false 关。"""

    anchor_merge_gap: int = 0
    """锚定时把相距不超过这么多字的票簇并成一个（2026-10-30，A31 北行 bxgb p45）。0＝关（缺省，不进参数哈希）。

    8-gram 投票按 ±`POOL_RADIUS`（8）合簇；同书异版时，一页里整理本多出一整句（北行 p45 整理本有
    「又承應人指其首曰幾時得這些髮長起去」17 字，清刻本删了），这一句前后两半的票落在相差 17 的两个偏移上，
    互相当成对手：前半 39 票、后半 65 票，占比与优势都不够，整页锚不上。两个簇其实都在同一窗口里——
    只要相距不超过 `WINDOW_PAD`（60），起点取靠前那个，窗口右侧照样盖得住。
    只在正常投票失败、没有页钉位时才走；合并后仍要过同一套绝对票数、占比／优势判据（次高票簇是窗口外的票）。
    已锚上的页逐字节不变。上限 `WINDOW_PAD`。"""

    anchor_pool_radius: int = 0
    """锚定投票合簇半径覆盖（0＝用 `align_eval.POOL_RADIUS` 缺省 8，不进参数哈希）。"""
    anchor_wildcard: str = ""
    """锚定单字通配符（如 `"〓"`；空串＝关，不进参数哈希）。设了以后语料字流保留该字符占原位，
    n-gram 索引与查询按单位置通配，但永不把占位符作为 gold 字输出。"""
    anchor_fold_variants: bool = False
    """锚定与 difflib 比较时按 `VariantMap` 做 1:1 异体归一（False＝关，不进参数哈希）。
    输出的 `align_char` 仍保留参校本原字形；归一命中但原字不同者 `align_op` 仍记 `"replace"`。"""
    anchor_fallback_gram: int = 0
    """主 8-gram 锚定失败时退级重试的 n-gram 长度（如 6；0＝关，不进参数哈希）。"""
    anchor_min_vote_frac: float = 0.0
    """锚定最高票占比下限覆盖（0＝用 `align_eval.MIN_VOTE_FRAC` 缺省 0.15，不进参数哈希）。"""
    anchor_min_dominance: float = 0.0
    """锚定最高票优势倍数下限覆盖（0＝用 `align_eval.MIN_DOMINANCE` 缺省 2.0，不进参数哈希）。"""

    replace_max_len: int = 3
    """等长 replace 段的长度上限（见 `align_label.replace_len_gate`）。3＝缺省（不进参数哈希）。
    同书异版、整理本整段录入的书可按册放宽（北行 bxgb 取 12）：两头仍要被 equal 夹住。
    只多给整理本字，放行照旧要 `lib_gate`／seed_admit 的库证据。"""

    replace_edge_relax: str = ""
    """页边 replace 段放宽：``"end"`` 页末、``"both"`` 页末＋页首，空串＝关（2026-12-04 CV0 接 CV4 半成品；通用，缺省关，不进参数哈希）。
    全唐文 031–060 页末单格 151 格、页首单格 151 格因窗口多留页外字而不等长，永远拿不到整理本字；
    放宽后只取贴着 equal 的那几个语料字（见 `align_label.edge_replace_ok`），段长 ≤`replace_max_len`、贴边 equal ≥2，
    且要库证据佐证（`edge_corroborate`：库字＝参照字、异体、同字组、字对表，或参照字在库候选里），挡掉位置错配。
    只多给整理本字，放行照旧要 `lib_gate`／收尾的证据。"""

    fuzzy_replace: bool = False
    """近形模糊配对（2026-12-19，KX 康熙字典第 4 册 ref_gap；做法与数字见 `align_ref_fuzzy` 模块头）。缺省关（关时不进参数哈希）。
    difflib 的非 equal 缺口区里，参校有字却因不等长／没被 equal 夹住／段长 >3 整段被丢，这里按格自己的候选
    （库＋OCR 前 `fuzzy_topk`）、异体、形近字组逐字再配；相似度 ≥`fuzzy_chars_sim` 的进 `chars`
    （`align_op=replace`、`src=fuzzy`，照常过 `lib_gate`），其余只记 `ref_hint`（点校候选，不进放行链）。
    只对 legacy 整页 8-gram 对位页生效，已有对位字的格不动。各套书通用。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    fuzzy_max_len: int = 8
    """`fuzzy_replace`：缺口区载体侧长度上限（格数）。"""
    fuzzy_topk: int = 5
    """`fuzzy_replace`：每格候选看前几名。"""
    fuzzy_min_sim: float = 0.7
    """`fuzzy_replace`：配对相似度下限（0.9 候选命中、0.85 异体、0.7 形近字组／look_alike）。"""
    fuzzy_chars_sim: float = 0.9
    """`fuzzy_replace`：相似度 ≥ 它的写进 `chars`，低于它的只记 `ref_hint`。"""

    lib_gate_near: bool = False
    """库证据闸不丢字组内的对。2026-12-04 CV0 接 CV4 半成品，通用，缺省关：库认的字与整理本字**同属一个注册字组**
    （`groups.registry.groups_of`）时不丢参照字；组外照丢。全唐文 031–060 库证据闸丢的 466 格里同组的约 330 格，
    几乎全是 干/千、己/已（纯文意组），丢了参照字收尾的字组就没法按文意判。只多给整理本字，放行照旧要收尾证据。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_relaxed: bool = False
    """坐标对位的三条补路（2026-10-31，史記文淵閣本册 01–03；见 `align_ref_coord._coord_relaxed`）：
    圈号「○」格不占整理本字位、几何拟不上时按 Step3 格号配、职名分支切的列格数等于字数时按次序配。
    起因：册 01–03 坐标对位退回的 411 列里，158 列是考證／注文的「○」把其后字位挤错一格（与现役对位冲突），
    180 列是目录、卷端题列、职名页字距不匀，几何行号拟不上；这些格因此没有整理本字，只能人审。
    配上的列照旧过 `_coord_conflict` 与错位闸。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""


    coord_circle_ext: bool = False
    """圈号「○」对位补强（2026-11-12，GUJI-767；要 `coord_relaxed` 开着；通用：任何整理本不录圈号的书都可开）：
    史記 r41 有 56 列因 ○ 对位错开。四处补口：①圈号认定放宽到字形库前 3 名（`_is_circle(ext)`）；
    ②夹注 a/b 都是圈号的整格也算圈号格；③`coord_dp`／`coord_dp_flat` 保底对位把圈号格当可跳单元（不配字，
    记空格位，让 `symbol_ref_blank` 能放行）；④有圈号而几何拟不上时按格号配（格号差计入前面的圈号格数）。
    False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_dp: bool = False
    """坐标对位的载体字保底（2026-11-02，史記文淵閣本；见 `align_ref_coord.coord_dp`）：几何配不上
    （格数对不上／有歧义／错位）或被「与现役对位冲突」整列退回的列，改用格序列与整理本单元序列的单调对齐，
    载体字吻合够多才认，只给配上的格字。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_dp_skip_cost: float = 0.0
    """`coord_dp` 每跳过一个格或整理本单元扣的分（2026-11-13，史記 r53，A22）：0＝不扣（缺省，不进参数哈希）。
    不扣时单调对齐会花两次跳过（跳一格＋跳一个整理本单元）去换一处载体字吻合，整列后半错开一格：
    换字形库后某格载体字恰好等于下一格的整理本字（形近，如僮格认成「僕」），整理本字就整体错位，
    再经 match_ref 放行成错字（r53 33:101:5、35:84:2、37:194:3）。开了以后对齐打分还给「整理本字在这一格库匹配前几名里」
    的一对记 `COORD_DP_TOPK_CREDIT`（0.5，与收格同一份证据）。设 0.6：两次跳过（1.2）要换来比原位多 1.2 分以上才错开；
    真有并格／印章假格时错开后吻合的是后面整段，不受影响。史記 33/35/37/41 四册对比见 PR。"""

    coord_dp_flat: bool = False
    """载体字按逐字字序对齐（2026-11-03，史記文淵閣本；见 `align_ref_coord.coord_dp_flat`，要 `coord_dp` 开着）：
    `coord_dp` 也配不上的列再试一次——夹注段拆成先右行后左行的逐字序列，可多跳几格（印泥假格、夹注右行多写一两字），
    载体字相同够多才认，只给有字形证据的格。起因：卷首叶题署行（大印压着、字距拉开）与夹注右行字数与整理本「|」
    不同的列整列没有整理本字（第 4 轮 S／D 类约 150 格）。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    alt_select: str = "align"
    """row_segment `alt_cut` 的备选列在哪一步定（2026-11-04，史记第 9 轮，A22 评审过）：
    "align"＝本步按坐标对位吻合数挑（现行，缺省，不进参数哈希）；"admit"＝本步只出候选列（`alt_cand`）与
    备选那份坐标对位（`alt_draft`），seed_admit 两套都准入后按列定（见 `products.alt_view`）。"""


    alt_text_count_slack: int = -1
    """不分行参照页挑备选候选列的门槛补一条（2026-11-20，脉经 01）：备选那份库匹配高分格（cov≥`ALT_TEXT_COV`）的**个数**
    不比主切法少 slack 个以上，也进候选。按占比算时，漏认的雙行小注拆对后格多了、小字库匹配分又偏低，占比反而降
    （01 30:7 主 12/23、备选 12/29），正确的备选进不了候选。-1＝关（缺省，不进参数哈希）。"""

    coord_title_trust: bool = False
    """题列信坐标对位（2026-11-03，史記文淵閣本第 2 页）：本列坐标字整串合 `coord_title_formula`，且坐标对位几何上一格对一字
    （格数相等才会到这里）→ 不因「与现役对位冲突」退回整列，强冲突也不退（仍拦「空格位上库认出了字」）。
    起因：卷端页大印把题列字形认成乱码，现役 difflib 在乱码载体里把「全／書」对到错的格，「欽定四庫全書」整列被退回、
    六格没有默认字。题列整串合固定式、格数＝字数，位置不可能错。冲突格仍记进 `coord_conflict_ids`。
    False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_shift_needs_pair: bool = False
    """邻格错位要两格互证（2026-11-04，全唐文 r10 册 006 p81 列 3）：孤立弱冲突的「非邻格错位」一条，原来只要现役字等于
    邻格的坐标字就算整列错一位、判强冲突、整列退回。真的整列错一位，邻格本身的现役 equal 也会跟着错开；邻格没有现役
    equal（或现役 equal 与它自己的坐标字相同）时，这一格只是现役 difflib 把形近字（紛／綸）单字孤立对错了。开了这条，
    这种单边「邻格错位」照孤立弱冲突算（仍要整列只此一格、同列至少 `COORD_WEAK_MIN_AGREE` 格全同）。
    False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_pair_no_sub: bool = False
    """`coord_shift_needs_pair` 不管夹注半格（2026-11-05，全唐文 r11 册 007 p47 列 3）：冲突格或那个邻格是夹注半格
    （sub a／b）时不走两格互证，照原「邻格错位」判。夹注右行／左行的格序与整理本单元序可以差一格（「其闕／六」坐标按行序给成
    其／闕／六），现役在半格上又多半没有 equal，两格互证在这里会把真错位当孤立认错放过。只在 `coord_shift_needs_pair` 开时起作用。
    False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_conflict_pair_only: bool = False
    """坐标对位与现役对位冲突只退冲突的那一格（2026-11-06，A32 D02 深挖，A31 裁定）：原来整列退回（vol01 p1 列 9、
    vol16 p1 列 9、vol35 p67 列 8 等 20 格，大印遮住的格因此没有整理本字、落 D02）。开了以后，「与现役对位冲突」的列若
    冲突格不多于 `COORD_PAIR_MAX`（2）、两个冲突格不相邻、冲突格的现役字不是邻格的坐标字（没有整列错一位的迹象）、
    同列现役 equal 与坐标全同的格至少 `COORD_PAIR_MIN_AGREE`（3），列照用，冲突格不给整理本字（仍记进 coord_conflict_ids，
    seed_admit 不放 match_ref）。「空格位上库认出了字」那条不在此列。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_conflict_drop_bad: bool = False
    """「与现役对位冲突」只丢冲突格、不整列退回，比 `coord_conflict_pair_only` 宽（2026-11-13，ZM 殿本 vol05 p1 列 4／p101 2:19／
    p177 列 9：现役 ngram 把一格配到别列的字上，坐标字是对的，整列坐标参校字却全被退回，十几格变「有遮挡且参校本缺」）。
    开了以后，冲突列只要同列现役 equal 与坐标全同的格至少 `COORD_DROP_MIN_AGREE`（3）且不少于冲突格数（整列错一位时
    全同格近乎为零）、冲突格里现役字恰是邻格坐标字的不到一半（有两格以上才算整列错位迹象），列照用，只去冲突格
    （冲突格不给坐标整理本字，仍记进 coord_conflict_ids，seed_admit 不放 match_ref；
    现役对位里这一格的字改成坐标字、op 记 replace，参校字显示坐标字，不再显示现役配错的字）。坐标判空的冲突格仍整列退回。
    稀疏列例外（vol05 p1 列 4，字形库重学后印章下首格首选变了）：同列现役 equal 只有这一个冲突格、没有任何全同格、
    且它的现役字不是邻格坐标字时，也只丢这一格（此时全同格 ≥3 的要求不适用）。
    与 `coord_conflict_pair_only` 同开时先试 pair_only 的严口径，不成再试这一条。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_legacy_line_guard: bool = False
    """现役跨行借字不算冲突（2026-11-13，史記 r60 37:2:6–7，A22；通用：任何逐列本都可开）：参校本某列缺字（卷端题署
    「唐諸王侍讀率府長史張守節」缺「正義」两字）时，现役 difflib 按整页字流对位，会把图上多出的字配到后面别的行里的同字
    （下一列夹注开头的「正義」），整段错开，下一列「匈奴列傳第五十」的现役字跟着错配（7:8 配成夹注里的「平」）；
    坐标对位本来配对了这一列，却因「与现役对位冲突」整列退回。开了以后，坐标对位定了列↔行的列里，现役 equal 字
    **不在本列整理本行里**的格（跨行借来的字）不当现役证据：冲突闸、冲突格清单都不算它；本列坐标对位给了这一格字的，
    现役字改成坐标字、op 记 replace（同 `coord_conflict_drop_bad` 的改法）；坐标没给字的格现役字不动。
    False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""

    coord_blank_ink: bool = False
    """整理本空格位上有墨的列照样按格位配（2026-11-06，A22 S02 深挖，Sheldon 定「这几列没有必要完全挡住」）：
    ①整理本一行中间有空格位、图上那几位有墨（满文字母、印文、碎笔）时，不要求字位对的格连续，按格位配
    （`align_ref_coord._gap_column`）；②「空格位上库认出了字」不再整列退回，只把那几格记进 `coord_conflict_ids`——
    要同列其余格的字与坐标字大多一致（`COORD_BLANK_HIT_*`），否则照旧整列退回。空格位上的格记 `ref_char=""`，
    由 seed_admit `blank_ink_nonchar` 判非字或留审。起因：vol19 p155–158 满文页整列退回（S02 11 格＋S01 31 格）、
    vol10 p86 大印漏认的印文格。False＝关（缺省，不进参数哈希）。
    【暂缺省关·待补证据·适用范围（12-21 开关扫描，CV4）】对位放宽类：翻转格要人点／补证据（殿本01 审→放；史記03/全唐文书层已开同类）。CV0 12-21 定：需第二种版式册上审→放≥30 格看图零错，并先定掉 殿本 01:112:3:21 漸→逐，才改缺省开"""


    @model_serializer(mode="wrap")
    def _drop_off_rare(self, handler):
        """`rare_topk == 0` 时不进 dump：没开的书 `params_hash` 与加字段前逐位相同。
        `page_pins` 为空同理（三个钉位字段一并去掉）。"""
        d = handler(self)
        if isinstance(d, dict) and not self.rare_topk:
            d.pop("rare_topk", None)
        if isinstance(d, dict) and not self.read_3c:
            d.pop("read_3c", None)
        if isinstance(d, dict) and not self.page_pins:
            for k in ("page_pins", "page_pins_fingerprint", "pin_min_equal_frac"):
                d.pop(k, None)
        if isinstance(d, dict) and self.coord_col_shift:
            d.pop("coord_col_shift", None)
        if isinstance(d, dict) and not self.anchor_merge_gap:
            d.pop("anchor_merge_gap", None)
        if isinstance(d, dict):
            for k in ("anchor_pool_radius", "anchor_wildcard", "anchor_fold_variants",
                      "anchor_fallback_gram", "anchor_min_vote_frac", "anchor_min_dominance"):
                if not getattr(self, k):
                    d.pop(k, None)
        if isinstance(d, dict) and not self.anchor_neighbor:
            for k in ("anchor_neighbor", "neighbor_min_frac", "neighbor_min_len", "neighbor_max_spread"):
                d.pop(k, None)
        if isinstance(d, dict) and d.get("gap_noref_ratio") == 3:
            d.pop("gap_noref_ratio", None)
        if isinstance(d, dict) and not self.fixed_lines:        # 缺省关（CV0 12-22 定：单列一批，核对页用户点完零错再开）：关时不进 dump
            d.pop("fixed_lines", None)
            d.pop("fixed_line_min_same", None)
        elif isinstance(d, dict) and d.get("fixed_line_min_same") == 4:
            d.pop("fixed_line_min_same", None)
        if isinstance(d, dict):
            for k, dv in (("gap_anchor_min", 4), ("gap_max_len", 80)):
                if d.get(k) == dv:
                    d.pop(k, None)
        if isinstance(d, dict) and not self.page_fill:
            for k in ("page_fill", "fill_min_ratio", "fill_prior", "fill_line_pad", "fill_min_gap"):
                d.pop(k, None)
        if isinstance(d, dict) and self.page_fill not in (2, 3):
            for k in ("flow_min_same", "flow_window"):
                d.pop(k, None)
        if isinstance(d, dict) and not (self.page_fill == 3 and self.fill_second_opinion):
            d.pop("fill_second_opinion", None)
        if isinstance(d, dict) and not self.title_whole_match:
            for k in ("title_whole_match", "title_min_len", "title_min_ratio", "title_max_hits"):
                d.pop(k, None)
        if isinstance(d, dict) and not (self.page_fill or self.title_whole_match):
            d.pop("fill_margin", None)
        if isinstance(d, dict) and self.replace_max_len == 3:
            d.pop("replace_max_len", None)
        if isinstance(d, dict) and not self.replace_edge_relax:
            d.pop("replace_edge_relax", None)
        if isinstance(d, dict) and not self.lib_gate_near:
            d.pop("lib_gate_near", None)
        if isinstance(d, dict) and not self.fuzzy_replace:
            for k in ("fuzzy_replace", "fuzzy_max_len", "fuzzy_topk", "fuzzy_min_sim", "fuzzy_chars_sim"):
                d.pop(k, None)
        if isinstance(d, dict) and not self.coord_relaxed:
            d.pop("coord_relaxed", None)
        if isinstance(d, dict) and not self.coord_circle_ext:
            d.pop("coord_circle_ext", None)
        if isinstance(d, dict) and not self.coord_dp:
            d.pop("coord_dp", None)
        if isinstance(d, dict) and not self.coord_title_trust:
            d.pop("coord_title_trust", None)
        if isinstance(d, dict) and not self.coord_shift_needs_pair:
            d.pop("coord_shift_needs_pair", None)
        if isinstance(d, dict) and not self.coord_pair_no_sub:
            d.pop("coord_pair_no_sub", None)
        if isinstance(d, dict) and not self.coord_dp_flat:
            d.pop("coord_dp_flat", None)
        if isinstance(d, dict) and not self.coord_dp_skip_cost:
            d.pop("coord_dp_skip_cost", None)
        if isinstance(d, dict) and not self.coord_conflict_pair_only:
            d.pop("coord_conflict_pair_only", None)
        if isinstance(d, dict) and not self.coord_conflict_drop_bad:
            d.pop("coord_conflict_drop_bad", None)
        if isinstance(d, dict) and not self.coord_blank_ink:
            d.pop("coord_blank_ink", None)
        if isinstance(d, dict) and not self.fill_fingerprint:
            d.pop("fill_fingerprint", None)
        if isinstance(d, dict) and not self.ref2_fingerprint:
            d.pop("ref2_fingerprint", None)
        if isinstance(d, dict) and not self.ref2_fingerprint and self.ref2_fill_gaps:
            d.pop("ref2_fill_gaps", None)          # 没有备用参校本且取缺省（开）＝不进 dump／指纹；写 false 的照进 dump，免得重建参数时被缺省盖掉
        if isinstance(d, dict) and not self.coord_legacy_line_guard:
            d.pop("coord_legacy_line_guard", None)
        if isinstance(d, dict) and self.alt_select == "align":
            d.pop("alt_select", None)
        if isinstance(d, dict) and self.alt_text_count_slack < 0:
            d.pop("alt_text_count_slack", None)
        if isinstance(d, dict) and d.get("variant_graph_fingerprint", "") in ("", VARIANT_GRAPH_BASELINE):
            d.pop("variant_graph_fingerprint", None)
        return d

    def model_post_init(self, _ctx) -> None:
        if not self.corpus_fingerprint:
            from .context_decide import corpus_fingerprint
            object.__setattr__(self, "corpus_fingerprint",
                               corpus_fingerprint([self.corpus]))
        if self.page_pins and not self.page_pins_fingerprint:
            from .context_decide import corpus_fingerprint
            object.__setattr__(self, "page_pins_fingerprint",
                               corpus_fingerprint([str(corpus_path(self.page_pins))]))
        if not self.variant_graph_fingerprint:
            from .context_decide import corpus_fingerprint
            from ..variants import DEFAULT_VARIANTS_JSON
            object.__setattr__(self, "variant_graph_fingerprint",
                               corpus_fingerprint([str(DEFAULT_VARIANTS_JSON)]))


#: 锚定载体是**刻本字位**：没有标点、没有整理者补的注记。语料这一侧必须同样
#: 只留汉字，否则 8-gram 永远对不上——`真定在春秋時屬鮮虞國` 在原文里是
#: `……行者。真定在春秋時屬鮮虞國，爲晉所滅。` 中间夹着句读。
#: 四庫總目那份语料标点密度 0.000（几乎没有标点），所以这条一直没暴露；
#: 北行日錄校對本是 0.215，7/7 页全部锚定失败（"语料里一个 n-gram 都没命中"）。
#: 2026-11-06 起连扩展 A、B–J 一起留（`utils/han_ranges.py`；原先只留 [一-鿿]，扩展区字被删、对位丢段）。
from ..utils.han_ranges import NON_HAN_RE as _NON_HAN_RE  # noqa: E402


@lru_cache(maxsize=4)
def _corpus_text(path: str) -> str:
    """语料 → **只留汉字**的一维字流。

    ⚠️ 必须与 `_corpus_index` 用同一个字符串：`label_page` 拿 `anchor_page` 给的
    偏移去切 `corpus[lo:hi]` 当窗口，文本与索引不同源的话偏移就错位了。
    两者都走本函数（本函数带 lru_cache），保证同源。
    """
    p = Path(path)
    if not p.exists():
        return ""
    # 兼容汉字（U+F900–FAFF）先折成统一汉字再筛：不折的话它们落在筛子外被整个删掉，对位从那里错开一格
    from ..utils.cjk_compat import fold_compat
    return _NON_HAN_RE.sub("", fold_compat(p.read_text(encoding="utf-8")))


@lru_cache(maxsize=4)
def _corpus_index(path: str):
    from ..clustering.align_label import build_ngram_index
    return build_ngram_index(_corpus_text(path))


@lru_cache(maxsize=4)
def _corpus_text_with_wildcard(path: str, wildcard: str) -> str:
    """语料 → 汉字 + 单字符占位符（如 `〓`）的一维字流，供 `anchor_wildcard` 使用。"""
    p = Path(path)
    if not p.exists():
        return ""
    if not wildcard or len(wildcard) != 1:
        return _corpus_text(path)
    from ..utils.cjk_compat import fold_compat
    from ..utils.han_ranges import HAN_CLASS
    pat = re.compile(f"[^{HAN_CLASS}{re.escape(wildcard)}]")
    return pat.sub("", fold_compat(p.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def _variant_fold_map() -> dict[str, str]:
    """`VariantMap` 的 1:1 归一字典（已剔 `never_group` 并套用 `pair_kind`）。"""
    from ..clustering.variants import VariantMap
    vm = VariantMap.load()
    return {k: v for k, v in vm._map.items() if len(k) == 1 and len(v) == 1}


@lru_cache(maxsize=8)
def _corpus_index_ex(path: str, gram: int, wildcard: str, fold_variants: bool):
    """带通配符／异体归一／自定义 n-gram 长度的缓存索引。"""
    from ..clustering.align_eval import build_ngram_index
    text = _corpus_text_with_wildcard(path, wildcard) if wildcard else _corpus_text(path)
    vmap = _variant_fold_map() if fold_variants else None
    return build_ngram_index(text, gram, wildcard=wildcard or None, variant_map=vmap)


def _anchor_runtime(p: "AlignRefParams") -> tuple[str, dict[str, list[int]], dict]:
    """返回 `(corpus_text, corpus_index, anchor_kw)`；全默认时走原有缓存路径。"""
    from ..clustering.align_eval import GRAM, MIN_DOMINANCE, MIN_VOTE_FRAC, POOL_RADIUS
    wc = p.anchor_wildcard if len(p.anchor_wildcard) == 1 else ""
    if not (wc or p.anchor_fold_variants or p.anchor_pool_radius or p.anchor_fallback_gram
            or p.anchor_min_vote_frac or p.anchor_min_dominance):
        return _corpus_text(p.corpus), _corpus_index(p.corpus), {}
    text = _corpus_text_with_wildcard(p.corpus, wc) if wc else _corpus_text(p.corpus)
    vmap = _variant_fold_map() if p.anchor_fold_variants else None
    index = _corpus_index_ex(p.corpus, GRAM, wc, p.anchor_fold_variants)
    kw: dict = {
        "pool_radius": p.anchor_pool_radius or POOL_RADIUS,
        "min_vote_frac": p.anchor_min_vote_frac or MIN_VOTE_FRAC,
        "min_dominance": p.anchor_min_dominance or MIN_DOMINANCE,
        "wildcard": wc or None,
        "variant_map": vmap,
    }
    if p.anchor_fallback_gram > 0 and p.anchor_fallback_gram != GRAM:
        fg = p.anchor_fallback_gram
        kw["fallback_grams"] = (fg,)
        kw["fallback_indexes"] = {fg: _corpus_index_ex(p.corpus, fg, wc, p.anchor_fold_variants)}
    return text, index, kw


@lru_cache(maxsize=4)
def _conv_mask(path: str) -> str:
    """转繁副本 → 与 `_corpus_text(path)` 逐位对齐的 '0'/'1' 串（'1'＝这位被转繁转过）；不是转繁副本给空串。
    转繁是 1:1（`utils.ref_script.to_trad`），两份文本都只留汉字、长度相同；对不上长度（读坏了）也给空串、当没转。"""
    from ..utils.ref_script import source_of
    src = source_of(path)
    if src is None or not src.exists():
        return ""
    a, b = _corpus_text(str(src)), _corpus_text(path)
    return "".join("1" if x != y else "0" for x, y in zip(a, b)) if len(a) == len(b) else ""


def _pin_file(name: str) -> Path:
    return Path(corpus_path(name))


@lru_cache(maxsize=4)
def _page_pin_rows(name: str) -> dict[tuple[str, int], tuple[str, int]]:
    """`page_pins` 文件 → {(册 id, 页号): (半叶头文字, row_offset)}。读不到、坏行一律当没有（不炸）。
    `row_offset` 缺省或不是整数＝0（老钉位表逐字节不变）。"""
    p = _pin_file(name)
    if not p.exists():
        return {}
    out: dict[tuple[str, int], tuple[str, int]] = {}
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            r = json.loads(ln)
            off = r.get("row_offset", 0)
            out[(str(r["book"]), int(r["page"]))] = (str(r["head"]).strip(),
                                                      off if isinstance(off, int) and not isinstance(off, bool) else 0)
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _page_pin_heads(name: str) -> dict[tuple[str, int], str]:
    """`page_pins` 文件 → {(册 id, 页号): 半叶头文字}（不含 row_offset，见 `_page_pin_rows`）。"""
    return {k: v[0] for k, v in _page_pin_rows(name).items()}


_page_pin_heads.cache_clear = _page_pin_rows.cache_clear      # 老测试／调用方清缓存的入口不变


@lru_cache(maxsize=4)
def _head_index(corpus: str) -> tuple[dict[str, int], dict[str, int]]:
    """整理本逐列本的半叶头 → (行表下标, `_corpus_text` 里的字偏移)。

    偏移按 `_corpus_text` 同一把尺子（折兼容汉字、只留 `utils/han_ranges` 的汉字）逐行累计，不借
    `RefLine.han_start`（后者不折兼容汉字，遇到兼容汉字会和 `_corpus_text` 错开）。"""
    from ..utils.cjk_compat import fold_compat
    from .align_ref_coord import GRID_HEADER, ref_lines
    lines, _ = ref_lines(corpus)
    line_of = {ln.head: ln.idx for ln in lines if ln.leaf_start and ln.head}
    off_of: dict[str, int] = {}
    n = 0
    for raw in Path(corpus).read_text(encoding="utf-8").splitlines():
        if raw.startswith(GRID_HEADER):
            off_of.setdefault(raw[len(GRID_HEADER):].strip(), n)
            continue
        n += len(_NON_HAN_RE.sub("", fold_compat(raw)))
    return line_of, off_of


@lru_cache(maxsize=4)
def _line_offsets(corpus: str) -> list[int]:
    """逐列本每一行（`parse_lines` 的行表下标）在 `_corpus_text` 里的字偏移，尺子同 `_head_index`。
    只给 `row_offset≠0` 的钉位用（要从半叶头往前后挪若干行）。"""
    from ..utils.cjk_compat import fold_compat
    offs: list[int] = []
    n = 0
    for raw in Path(corpus).read_text(encoding="utf-8").splitlines():
        if raw.startswith("#"):
            continue
        offs.append(n)
        n += len(_NON_HAN_RE.sub("", fold_compat(raw)))
    return offs


def page_pin_row_offset(p: "AlignRefParams", book: str, page: int) -> int:
    """这一页钉位的 `row_offset`（有效钉位才算；没钉、头找不到＝0）。"""
    pin = page_pin(p, book, page)
    return _page_pin_rows(p.page_pins)[(book, page)][1] if pin else 0


def page_pin(p: "AlignRefParams", book: str, page: int) -> tuple[str, int, int] | None:
    """这一页的钉位 → (半叶头, 行表下标, 字偏移)；没配、没钉、头在整理本里找不到 → None。

    `row_offset`（钉位行可选整数，缺省 0）：识别第 c 列对整理本「半叶头后第 c−1+row_offset 行」，
    即整理本这半叶的行界与书上的页差几行（汉书23 p5/p6/p7 偏 1／2／1 行）。≠0 时第三项（字偏移）
    是挪过之后那一行的起点，对位窗口随之挪；第二项仍是半叶头所在行（半叶边界以它为准）。"""
    if not p.page_pins:
        return None
    hit = _page_pin_rows(p.page_pins).get((book, page))
    if not hit or not hit[0]:
        return None
    head, k = hit
    line_of, off_of = _head_index(p.corpus)
    if head not in line_of or head not in off_of:
        return None
    if k:
        offs = _line_offsets(p.corpus)
        if offs:
            return head, line_of[head], offs[min(max(line_of[head] + k, 0), len(offs) - 1)]
    return head, line_of[head], off_of[head]


def dzg_null_pinned(book: str, page: int) -> bool:
    """这一页在 `corpus/daizhige/page_pins.jsonl` 里钉成 `dzg: null`（整理本里没有这一页，如错收的他书页）。

    2026-11-04（A22 第4轮，殿本 vol56 p75–78）：row_segment 配页认这个钉页、不带先验，但坐标对位
    原先照样按格位把整理本那一段（错收的《揮麈錄》）配上来，`ref_lib_coord` 一开机器字也跟着错。
    钉成 null 的页不做坐标对位。不另进参数哈希：钉页改动会让本册 row_segment 的
    `page_map_fingerprint` 变，下游一路过期，本步随之重跑。"""
    return (book, int(page)) in _dzg_null_pins(_dzg_pins_sig())


def _dzg_pins_sig() -> tuple:
    f = Path(corpus_path("daizhige")) / "page_pins.jsonl"
    try:
        st = f.stat()
        return (str(f), st.st_mtime_ns, st.st_size)
    except OSError:
        return (str(f), 0, 0)


@lru_cache(maxsize=4)
def _dzg_null_pins(sig: tuple) -> frozenset:
    f = Path(sig[0])
    if not sig[2]:
        return frozenset()
    out = set()
    for ln in f.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln) if ln.strip() else None
        except ValueError:
            continue
        if isinstance(r, dict) and "dzg" in r and r["dzg"] is None and r.get("vol") and r.get("page") is not None:
            try:
                out.add((str(r["vol"]), int(r["page"])))
            except (TypeError, ValueError):
                continue
    return frozenset(out)


@register_step
class AlignRefStep(Step):
    spec = StepSpec(
        id="align_ref", title="4a 整理本对位", version="2.9", unit="cell",   # 参校本属性 reference_profile（B 块 2026-11-08，未声明的册逐字节不变、不升号）：none 页不读语料不对位、note「本页无参照（配置）」＋ref_kind，text 页不做坐标对位、不当借位邻页；2.9：逐列本全角「？」（录不出的字）按 〓 占一个字位（原先当标点丢掉、其后整列错一格，vol20 p133 列 5）；书级 coord_blank_ink 空格位有墨的列照样按格位配（缺省关、关时不进参数 dump；A22 S02 深挖 11-06，vol19 满文页）；2.8：对位字流与坐标偏移保留扩展 A、B–J 汉字（原先只留 U+4E00–9FFF，㣲 𮅕 𮪍 被删、对位断段；A23 诊断、A24 11-06）；2.7：逐列本小注里的全角空格占一个字位（两条小注并成一段时中间空一格，「無卷數　江西|廵撫採進本」此前右行后半整体上移一位，配不上退回旧对位、a/b 配错；A22 11-05）；2.6：row_segment 钉页 dzg:null 的页不做坐标对位（A22 11-04，殿本 vol56 p75–78 错收他书页）；2.5：按半叶头定位时，过了整理本半叶末行的列退回原因记 COORD_PAST_LEAF（A32 11-01，卷末印页）；2.4：页钉位 page_pins（GUJI-750 史记文渊阁，手写本冷启动锚不上）；2.3：卷首题列不因孤立弱冲突退回 coord_title_formula；2.2：印章页定不了位置时借邻页定位 coord_neighbor（A32）；2.1：按坐标对位 coord（overview#195）
        consumes=("glyph_match",), optional_consumes=("rare_candidates", "glyph_candidate", "cells"),
        optional_consumes_when=(("rare_candidates", "rare_5b_on"), ("glyph_candidate", "cand_3c_on"),
                                ("glyph_candidate", "fuzzy_3c_on")),     # fuzzy_replace 的候选里有 3c 一路（12-22 CV4：原先是不声明的隐藏依赖）
        produces=("align_ref",),
        params=AlignRefParams,
        needs=("corpus",),
        code_deps=("open_guji_cv.clustering.align_label",
                   "open_guji_cv.utils.jiazhu_order",
                   # 2026-09-27 加（任务书 D-多证人对齐策略）：非 legacy 策略还吃这两个
                   # 模块的算法——`report.witness` 装载证人/排序，`clustering.variants`
                   # 提供归一表。改了它们，`align_ref` 的非 legacy 产物也该判过期。
                   "open_guji_cv.report.witness",
                   "open_guji_cv.clustering.variants",
                   "open_guji_cv.steps.align_ref_coord",
                   # 2026-11-06 补登记（2.8 起 import，当时漏列）：对位字流留哪些汉字。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.utils.han_ranges",
                   # 2026-12-01 补登记（#2345 agree_as_unsure 起 import agree_unsure）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.steps.decide",
                   # 2026-12-04 补登记（lib_gate_near 起 import groups.registry 判同字组）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.groups.registry",
                   # 2026-12-16 补登记（CV3，_same_group 并认形近字组登记表）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.groups.near_registry",
                   # 2026-12-22 补登记（CV4，lib_gate_near 排除文意组：_same_group_near import groups.wenyi）。关时产物逐字节不变；指纹变更已在 CHANGELOG 写明
                   "open_guji_cv.groups.wenyi",
                   # 2026-12-11 补登记（CV0，v0.10.60 rc；page_fill 起懒加载 align_ref_fill，manager test_code_deps_coverage 拦）。本版 align_ref 本就过期
                   "open_guji_cv.steps.align_ref_fill",
                   # 2026-12-19 补登记（KX，fuzzy_replace 起懒加载 align_ref_fuzzy；缺省关，关时产物逐字节不变）
                   "open_guji_cv.steps.align_ref_fuzzy",
                   # 2026-12-12 补登记（CV0，v0.10.66 rc；a49ee128 起 import utils.gap.is_ref_missing）。本版 align_ref 本就过期
                   "open_guji_cv.utils.gap"),
        # `corpus` 缺省是仓内绝对路径（2026-09-29 K238），内容由 `corpus_fingerprint` 把关。
        path_params=("corpus",),
        # 参校本属性（册配置 reference_profile，B 块 2026-11-08）：声明了 none／text 的页按页进指纹，见 `_ref_kind`
        ref_profile_aware=True,
    )

    def _text_alt_draft(self, ctx: RunContext, p, page: int, match, ocr, rare, res: PageAlignRef,
                        alt_id: str = "a1") -> None:
        """不分行参照的页（`ref_kind="text"`）也让备选切法参加按列挑（row_segment `alt_nojz`／`alt_cut`，2026-11-19 脉经）：
        候选列逐列换成备选那份重做整页 8-gram 对位，备选列的对位字放进 `alt_draft.chars`，列记 `alt_cand`，
        交 seed_admit 两遍准入后按列定（`alt_select="admit"`）。坐标对位的页不走这里。"""
        cells = _opt(ctx, "cells", page)
        if cells is None or not cells.alt_columns:
            return
        cols = sorted({c.col for c in match.alt_columns if alt_id_of(c) == alt_id}
                      & {c.col for c in cells.alt_columns if alt_id_of(c) == alt_id})
        # 先按库匹配筛掉备选明显不像字的列（高分格占比比主切法低 ALT_TEXT_SLACK 以上；备选格网乱切的列）。
        # 不分行参照是整页 8-gram 对位，几列一起换会互相带坏，所以每列单换一遍、只取这一列的对位字。
        main_of = {c.col: c for c in match.columns}
        alt_of = alt_by_col(match.alt_columns, alt_id)
        cols = [c for c in cols if c in main_of and _alt_text_ok(main_of[c].chars, alt_of[c].chars,
                                                                       getattr(p, "alt_text_count_slack", -1))]
        if not cols:
            return
        chars = []
        for col in cols:
            rare_alt = ({k: v for k, v in rare.items() if _id_col(k) != col} if rare else rare)
            alt = self._run_legacy(ctx, p, page, match.with_alt([col], alt_id), ocr, rare_alt)["align_ref"]
            chars += [c for c in alt.chars if c.col == col]
        if alt_id != "a1":
            res.alt_more[alt_id] = AltMore(cand=cols, draft=AltDraft(chars=chars))
            return
        res.alt_cand = cols
        res.alt_draft = AltDraft(chars=chars)

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        out = self._run_page_kind(ctx, page)
        nc = _none_cols(ctx.book, page)
        if nc and "align_ref" in out:
            _strip_none_cols(out["align_ref"], nc)
        p = ctx.params_for(self)
        if (p.page_fill or p.title_whole_match) and "align_ref" in out:
            self._page_fill(ctx, _page_corpus_params(p, ctx, page), page, out["align_ref"])
        if p.fuzzy_replace and "align_ref" in out:
            self._fuzzy_fill(ctx, _page_corpus_params(p, ctx, page), page, out["align_ref"])
        if p.fixed_lines and "align_ref" in out:
            self._fixed_lines(ctx, p, page, out["align_ref"])
        if "align_ref" in out:
            self._gap_hint(ctx, _page_corpus_params(p, ctx, page), page, out["align_ref"])
        if getattr(p, "fill_fingerprint", "") and "align_ref" in out and out["align_ref"].coord:
            from ..utils.ref_script import reference_path
            fills = [(src, *_fill_text(str(reference_path(f)))) for src, f in fill_refs(ctx.book)]
            attach_ref_fill(out["align_ref"], [x for x in fills if x[1]])
        return out

    def _fixed_lines(self, ctx: RunContext, p: "AlignRefParams", page: int, ar: PageAlignRef) -> None:
        """`fixed_lines`：卷首固定署名行（`align_ref_fuzzy.fixed_line_cells`）→ 追加对位字。"""
        from . import align_ref_fuzzy as Z
        lines = Z.fixed_lines_table()
        if not lines:
            return
        match: PageMatch | None = _opt(ctx, "glyph_match", page)
        if match is None:
            return
        slots = slots_from_evidence(match, None, None)
        have = {c.id for c in ar.chars} | {c.id for c in ar.coord}
        got = Z.fixed_line_cells(slots, have, ctx.book.id, page, lines, min_same=p.fixed_line_min_same)
        got = [g for g in got if int(g[0].split(":")[2]) not in set(ar.none_cols)]       # 册配置声明无参照的列照旧（人写的优先）
        if not got:
            return
        new = [AlignRec(id=cid, col=int(cid.split(":")[2]), slot=int(cid.split(":")[3]), sub=None, align_char=rc,
                        align_op="equal" if rc == mc else "replace", ref_run=len(got), src="fixed_line") for cid, rc, mc in got]
        ar.chars = sorted([*ar.chars, *new], key=lambda c: (c.col, c.slot, c.sub or ""))

    def _gap_hint(self, ctx: RunContext, p: "AlignRefParams", page: int, ar: PageAlignRef) -> None:
        """`gap_hint`：等长缺口区按位置给参校字提示（`align_ref_fuzzy.gap_hints`）。只写 `ref_hint`／`cell_ref_kind`，不写 `chars`。"""
        from ..clustering.align_label import align_ops
        from . import align_ref_fuzzy as Z
        if p.witness_strategy != "legacy" or not p.corpus or not ar.anchored or ar.anchor_via not in ("ngram", "pin"):
            return
        if _ref_kind(ctx.book, page) != "text" and ar.coord:
            return
        match: PageMatch | None = _opt(ctx, "glyph_match", page)
        match = agree_unsure(match)
        if match is None:
            return
        rare = topk_src_map(ctx, page, p.rare_topk, p.read_3c) if p.rare_topk else None
        slots = slots_from_evidence(match, None, rare)       # 载体串与 `_run_legacy` 逐位相同
        if len(slots) < 12:
            return
        pin = page_pin(p, ctx.book.id, page)
        res = align_ops(slots, _corpus_text(p.corpus), _corpus_index(p.corpus), offset=pin[2] if pin else None)
        if res is None:
            return
        norm, window, ops = res
        nc = Z.noref_cols(norm, window, ops, anchor_min=p.gap_anchor_min, ratio=p.gap_noref_ratio)
        if nc:
            ar.none_cols = sorted(set(ar.none_cols) | set(nc))
        have = {c.id for c in ar.chars} | {c.id for c in ar.coord} | set(ar.ref_hint)
        from ..clustering.align_eval import anchor_page
        from ..clustering.align_label import window_block_ends
        from .align_ref_coord import ref_lines
        off = pin[2] if pin else anchor_page("".join(h for *_, h in norm), _corpus_index(p.corpus))
        ends = window_block_ends(ref_lines(p.corpus)[1], len(_corpus_text(p.corpus)), len(norm), off) if off is not None else ()
        got = Z.gap_hints(norm, window, ops, ctx.book.id, str(page), have, anchor_min=p.gap_anchor_min, max_len=p.gap_max_len,
                          block_ends=ends, conf={r.id: float(r.cov or 0.0) for cc in match.columns for r in cc.chars})
        if not got:
            return
        ar.ref_hint = {**ar.ref_hint, **{cid: rc for cid, rc, _ in got}}
        kinds = dict(ar.cell_ref_kind)
        for cid, _rc, _h in got:
            kinds.setdefault(cid, "gap")
        ar.cell_ref_kind = kinds

    def _fuzzy_fill(self, ctx: RunContext, p: "AlignRefParams", page: int, ar: PageAlignRef) -> None:
        """`fuzzy_replace`：缺口区近形模糊配对（`align_ref_fuzzy` 模块头）。已有对位字／坐标对位字／参校提示的格一个不动。"""
        from ..clustering.align_label import AlignedLabel, align_ops
        from . import align_ref_fuzzy as Z
        if p.witness_strategy != "legacy" or not p.corpus or not ar.anchored or ar.anchor_via not in ("ngram", "pin"):
            return
        if _ref_kind(ctx.book, page) != "text" and ar.coord:
            return
        match: PageMatch | None = _opt(ctx, "glyph_match", page)
        match = agree_unsure(match)
        if match is None:
            return
        # 载体串必须与 `_run_legacy` 逐位相同（OCR 一路恒缺席），否则缺口区对不上已出的对位字
        rare = topk_src_map(ctx, page, p.rare_topk, p.read_3c) if p.rare_topk else None
        slots = slots_from_evidence(match, None, rare)
        if len(slots) < 12:
            return
        pin = page_pin(p, ctx.book.id, page)
        text = _corpus_text(p.corpus)
        res = align_ops(slots, text, _corpus_index(p.corpus), offset=pin[2] if pin else None)
        if res is None:
            return
        norm, window, ops = res
        # 每格候选（首位在前）：库匹配 → 3f 外部 OCR → 3c 按图候选；只做相似度的证据，不改载体
        cands: dict[str, list[str]] = {}
        for cc in match.columns:
            for r in cc.chars:
                cands[r.id] = [c[0] for c in (r.candidates or [])]
        extra = []
        g3f = _opt(ctx, "glyph_ocr", page)
        if g3f is not None:
            extra.append({r.id: [c[0] for c in (getattr(r, "cands", None) or getattr(r, "topk", None) or [])]
                          for cc in g3f.columns for r in cc.chars})
        g3c = _opt(ctx, "glyph_candidate", page)
        if g3c is not None:
            if getattr(g3c, "trigger", None) is not None:       # 按需 3c（只算触发格，CV3 12-21 约定）：这一路要全格，稀疏的不能当「没候选」
                raise ValueError(f"align_ref p{page}：fuzzy_replace 读 3c 候选，但 glyph_candidate 是按需稀疏产物（trigger 不为空）；"
                                 "要么关 glyph_candidate 的按需触发，要么关 fuzzy_replace")
            extra.append(cand_topk_map(g3c, p.fuzzy_topk))
        for mp in extra:
            for k, v in mp.items():
                cur = cands.setdefault(k, [])
                cur += [x for x in v if x not in cur]
        have = {c.id for c in ar.chars} | {c.id for c in ar.coord}
        got = Z.fuzzy_labels(norm, window, ops, cands, ctx.book.id, str(page), have,
                             max_len=p.fuzzy_max_len, topk=p.fuzzy_topk, min_sim=p.fuzzy_min_sim)
        if not got:
            return
        strong = [AlignedLabel(cid, str(page), rc, hyp, "replace", run) for cid, rc, hyp, s, run in got
                  if s >= p.fuzzy_chars_sim]
        weak = {cid: rc for cid, rc, hyp, s, run in got if s < p.fuzzy_chars_sim}
        if strong:
            strong, _ = lib_gate(strong, match, p.lib_cov_min, near=p.lib_gate_near)
        kinds = dict(ar.cell_ref_kind)
        if strong:
            ar.chars = list(ar.chars) + [
                AlignRec(id=lab.instance_id, col=_col_of(lab.instance_id), slot=_slot_of(lab.instance_id),
                         sub=_sub_of(lab.instance_id), align_char=lab.char, align_op="replace",
                         ref_run=lab.op_run, src="fuzzy") for lab in strong]
            for lab in strong:
                kinds[lab.instance_id] = "diff"
                ar.ref_hint.pop(lab.instance_id, None)     # 补缺本的提示让位给主参校本的配对
        if weak:
            ar.ref_hint = {**ar.ref_hint, **{k: v for k, v in weak.items() if k not in ar.ref_hint}}
            for k in weak:
                kinds[k] = "diff"
        ar.cell_ref_kind = kinds

    def _page_fill(self, ctx: RunContext, p: "AlignRefParams", page: int, ar: PageAlignRef) -> None:
        """`page_fill`／`title_whole_match`：补缺参校字的格（`align_ref_fill` 模块头）；已有对位字的格一个不动。"""
        from . import align_ref_fill as F
        if p.witness_strategy != "legacy" or not p.corpus:
            return
        none_page = _ref_kind(ctx.book, page) == "none"
        if p.page_fill == 3 and none_page:
            return
        match: PageMatch | None = _opt(ctx, "glyph_match", page)
        match = agree_unsure(match)
        if match is None:
            return
        rare = topk_src_map(ctx, page, p.rare_topk, p.read_3c) if p.rare_topk else None
        slots = slots_from_evidence(match, None, rare)
        if not slots:
            return
        new: list = []
        kinds: dict[str, str] = {}
        if none_page:
            if not p.title_whole_match:
                return
            new, kinds = F.fill_titles(ar, ctx.book.id, page, slots, p)
            if any(c.align_op != "replace" for c in new):
                ar.anchored, ar.anchor_via = True, "title_whole"
        elif p.page_fill == 3:
            wits = fill_witnesses(ctx.book)
            if not wits:
                return
            new, kinds = F.fill_witness(ar, ctx.book.id, page, slots, p, wits)
            if p.fill_second_opinion:      # GUJI-797：主参校本有字的格，补缺本不同读法进 ref_fill（只作候选，先于下面 chars 追加，免得读到本补缺本自己补的字）
                for cid, (ch, src, m, n) in F.second_opinion(ar, ctx.book.id, page, slots, p, wits).items():
                    if cid not in ar.ref_fill:
                        ar.ref_fill[cid] = RefFillRec(char=ch, src=src, match=m, ctx=n)
        else:
            if not p.page_fill:
                return
            pin = page_pin(p, ctx.book.id, page)
            query = "".join(t[-1] for t in _norm_slots(slots))
            box = F.locate_leaf(p, ctx.book.id, page, pin, query, _corpus_index(p.corpus))
            fill = F.fill_flow if p.page_fill == 2 else F.fill_columns
            new, kinds = fill(ar, ctx.book.id, page, slots, p, lo_hi=box)
        # 全唐文 044–120 回放（12-11）：补回字与人裁一致——等字（参校＝机器）7/7，机器≠参校（replace）只 4/11（袷祫、為爲等异体、参校本归一）。
        # 机器≠参校的补回字不进 chars（不进放行链，守 12-10「机器字≠参校字不得盲读」），只记 ref_hint（点校候选）＋ cell_ref_kind=diff。
        if new:
            hint = {c.id: c.align_char for c in new if c.align_op == "replace"}
            new = [c for c in new if c.align_op != "replace"]
            if hint:
                ar.ref_hint = {**ar.ref_hint, **{k: v for k, v in hint.items() if k not in ar.ref_hint}}
                for k in hint:
                    kinds[k] = "diff"
            ar.chars = list(ar.chars) + new
        have = {c.id for c in ar.chars} | {c.id for c in ar.coord} | set(ar.ref_hint)
        for c in ar.chars:
            if c.align_op == "replace":
                kinds.setdefault(c.id, "diff")
        for c in ar.coord:
            if c.ref_char in F.PLACEHOLDERS:
                kinds.setdefault(c.id, "blank")
        for col, sl, sub, ch in slots:
            cid = f"{ctx.book.id}:{page}:{col}:{sl}{sub or ''}"
            if cid not in have and cid not in kinds:
                kinds[cid] = "none"
        ar.cell_ref_kind = kinds

    def _run_page_kind(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: AlignRefParams = ctx.params_for(self)  # type: ignore[assignment]
        p = _page_corpus_params(p, ctx, page)
        kind = _ref_kind(ctx.book, page)
        if kind == "none":
            # 册配置说这页本来就没有参照：不读语料、不锚定、不做坐标对位（不再记成「锚定失败」被当切分问题）
            return {"align_ref": PageAlignRef(page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                                              note=REF_NONE_NOTE, ref_kind="none")}
        match: PageMatch | None = _opt(ctx, "glyph_match", page)
        match = agree_unsure(match)
        p, match = _stroke_admit(p, match, lambda: _opt(ctx, "cells", page))
        ocr: PageOcr | None = None          # Step5-c 已删（2026-10-18）：OCR 这一路恒缺席
        rare = (topk_src_map(ctx, page, p.rare_topk, p.read_3c)
                if p.rare_topk else None)
        out = self._run_legacy(ctx, p, page, match, ocr, rare)
        if not kind and _page_ref(ctx.book, page) is None and _edge_noref(ctx, p, page, out["align_ref"]):
            ar0 = out["align_ref"]
            ar0.ref_kind = "none"
            ar0.note = REF_EDGE_NOTE + ("；" + ar0.note if ar0.note else "")
            return out
        if kind == "text":
            out["align_ref"].ref_kind = "text"
            if _coord_enabled(p, ctx.book) and match is not None:
                out["align_ref"].coord_note = REF_TEXT_COORD_NOTE
            if match is not None and match.alt_columns and getattr(p, "alt_select", "align") == "admit":
                self._text_alt_draft(ctx, p, page, match, ocr, rare, out["align_ref"])
                cells_ = _opt(ctx, "cells", page)
                for aid in (_more_alt_ids(match, cells_) if cells_ is not None else ()):
                    self._text_alt_draft(ctx, p, page, match, ocr, rare, out["align_ref"], alt_id=aid)
            return out
        if _coord_enabled(p, ctx.book) and match is not None and dzg_null_pinned(ctx.book.id, page):
            ar = out["align_ref"]
            ar.note = ((ar.note + "；") if ar.note else "") + "钉页 dzg:null（整理本无此页），不做坐标对位"
        elif _coord_enabled(p, ctx.book) and match is not None:
            def neighbors():
                for nb in (page + 1, page - 1):
                    if _ref_kind(ctx.book, nb):     # 无参照／不分列的邻页不拿来借位
                        continue
                    m = _opt(ctx, "glyph_match", nb)
                    m = agree_unsure(m)
                    if m is not None:
                        yield nb - page, m, (topk_src_map(ctx, nb, p.rare_topk, p.read_3c)
                                             if p.rare_topk else None)
            attach_coord(out["align_ref"], ctx.book.id, page, match, ocr, rare,
                         _opt(ctx, "cells", page), p.corpus,
                         neighbors=neighbors,
                         title_formula=p.coord_title_formula,
                         pin_line=(page_pin(p, ctx.book.id, page) or (None, None))[1],
                         pin_row_offset=page_pin_row_offset(p, ctx.book.id, page),
                         col_shift=p.coord_col_shift,
                         relaxed=p.coord_relaxed, dp=p.coord_dp, title_trust=p.coord_title_trust,
                         dp_flat=p.coord_dp_flat,
                         **({"circle_ext": True} if p.coord_circle_ext else {}),
                         ref_hint=True,
                         **({"shift_needs_pair": True} if p.coord_shift_needs_pair else {}),
                         **({"pair_no_sub": True} if p.coord_pair_no_sub else {}),
                         **({"pair_only": True} if p.coord_conflict_pair_only else {}),
                         **({"drop_bad": True} if p.coord_conflict_drop_bad else {}),
                         **({"blank_ink": True} if p.coord_blank_ink else {}),
                         consensus_not_same=True,   # 2026-12-22 删开关 coord_consensus_not_same，固化为默认
                         **({"dp_skip_cost": p.coord_dp_skip_cost} if p.coord_dp_skip_cost else {}),
                         **({"line_guard": True} if p.coord_legacy_line_guard else {}))
            cells = _opt(ctx, "cells", page)
            if match.alt_columns and cells is not None and cells.alt_columns:
                _choose_alt(out["align_ref"], ctx.book.id, page, match, ocr, rare, cells, p)
                if p.alt_select == "admit":
                    for aid in _more_alt_ids(match, cells):
                        _choose_alt(out["align_ref"], ctx.book.id, page, match, ocr, rare, cells, p, alt_id=aid)
        return out

    def _run_legacy(self, ctx: RunContext, p: "AlignRefParams", page: int,
                    match: PageMatch | None, ocr: PageOcr | None,
                    rare: dict | None) -> dict[str, BaseModel]:
        """8-gram 锚定 + difflib 的现役对位（2026-09-28 从 `run_page` 原样拆出，
        一行没改，坐标对位在 `run_page` 里接在它后面）。"""
        if match is None and ocr is None:
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note="没有库匹配或 OCR 候选产物")}
        if p.witness_strategy != "legacy":
            # 多证人策略走独立函数，自己算 slots/门槛——**不动 legacy 分支
            # 原有的检查顺序**（下面 corpus/text/slots 三条判据的先后次序，
            # 换了就会在多条同时失败时改变报出来的 note，是可观测的行为变化）。
            return {"align_ref": _run_multi_witness(ctx, p, page, match, ocr, rare)}
        if not p.corpus:
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note="未配置整理本")}
        text, c_index, anchor_kw = _anchor_runtime(p)
        if not text:
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note="整理本读不到", ref_unreadable=True)}
        slots = slots_from_evidence(match, ocr, rare)
        if len(slots) < 12:
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note=f"候选太少（{len(slots)}），锚不住")}

        from ..clustering.align_label import label_page
        # ⚠️ book 必须传真名：`label_page` 拼的是 `book:page:col:idx`，传空字符串
        # 会得到 ":24:1:2" 这种键，与产物的 "vol01:24:1:2" 对不上——查表全 miss，
        # 整理本通道一条都不触发（本轮实际踩到，靠比对键样例才发现）。
        pin = page_pin(p, ctx.book.id, page)
        cmask = _conv_mask(p.corpus) or None
        label_kw = {k: v for k, v in anchor_kw.items() if k not in ("fallback_grams", "fallback_indexes")}
        labs, ok = label_page(str(page), slots, ctx.book.id, text,
                              c_index,
                              offset=pin[2] if pin else None,
                              max_replace_len=p.replace_max_len,
                              edge_relax=p.replace_edge_relax, conv_mask=cmask, **label_kw)
        anchor_via = "pin" if pin else "ngram"
        if not ok and not pin and anchor_kw.get("fallback_grams"):
            from ..clustering.align_eval import anchor_page_fallback_diag
            query = "".join(t[-1] for t in slots)
            fb_diag, used_gram = anchor_page_fallback_diag(query, text, c_index, **anchor_kw)
            if fb_diag.anchored and fb_diag.offset is not None:
                labs, ok = label_page(str(page), slots, ctx.book.id, text,
                                      c_index, offset=fb_diag.offset,
                                      max_replace_len=p.replace_max_len,
                                      edge_relax=p.replace_edge_relax, conv_mask=cmask, **label_kw)
                anchor_via = f"ngram{used_gram}"
        if not ok and not pin and p.anchor_merge_gap > 0:
            off = merged_anchor(slots, c_index, p.anchor_merge_gap)
            if off is not None:
                labs, ok = label_page(str(page), slots, ctx.book.id, text,
                                      c_index, offset=off,
                                      max_replace_len=p.replace_max_len,
                                      edge_relax=p.replace_edge_relax, conv_mask=cmask, **label_kw)
                anchor_via = "merged"
        if pin and not _pin_holds(labs, slots, p):
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note=f"页钉位（{pin[0]}）后对不上：equal 字不足载体串的 {p.pin_min_equal_frac:.0%}")}
        if not ok and not pin and p.uncontested_relax:
            alt = _uncontested_fallback(ctx.book.id, page, slots, text,
                                        c_index, p)
            if alt:
                labs, ok, anchor_via = alt, True, "uncontested"
        if not ok and not pin and p.anchor_neighbor > 0:
            alt = _neighbor_fallback(ctx, p, page, slots, text, c_index)
            if alt:
                labs, ok, anchor_via = alt, True, "neighbor"
        ref2_path = ""
        if not ok and not pin and p.ref2_fingerprint:
            alt = _ref2_fallback(ctx, p, page, slots)
            if alt:
                labs, ok, anchor_via, ref2_path = alt[0], True, "ref2", alt[1]
        if not ok:
            # label_page 内部已经跑过一次 anchor_page，这里为了拿判据明细
            # 重算一次 anchor_page_diag——多一次 8-gram 投票，索引已缓存，
            # 只在锚定失败这条本就罕见的路径上多花这一点，换来的是不用再
            # 像本次一样临时写脚本复算才知道卡在票数还是占比/优势上。
            from ..clustering.align_eval import anchor_page_diag
            query = "".join(t[-1] for t in slots)
            diag = anchor_page_diag(query, c_index, **label_kw)
            return {"align_ref": PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.corpus_fingerprint,
                note=f"8-gram 锚定失败：{diag.reason}" if diag.reason else "8-gram 锚定失败",
                n_grams=diag.n_grams, n_votes=diag.n_votes,
                vote_frac=diag.vote_frac, dominance=diag.dominance)}

        if p.ref2_fill_gaps and p.ref2_fingerprint and not ref2_path:
            labs, ref2_ids = _ref2_fill_gaps(ctx, p, page, slots, labs)
        else:
            ref2_ids = frozenset()
        if p.replace_edge_relax:
            labs = edge_corroborate(labs, match)
        n_dropped = 0
        if match is not None:
            labs, n_dropped = lib_gate(labs, match, p.lib_cov_min, near=p.lib_gate_near)
        chars = [AlignRec(id=lab.instance_id, col=_col_of(lab.instance_id),
                          slot=_slot_of(lab.instance_id), sub=_sub_of(lab.instance_id),
                          align_char=lab.char, align_op=lab.op, ref_run=lab.op_run, conv=lab.conv,
                          src="ref2" if (ref2_path or lab.instance_id in ref2_ids) else "")
                 for lab in labs]
        return {"align_ref": PageAlignRef(
            page=page, anchored=True, corpus_fingerprint=p.corpus_fingerprint,
            chars=chars, n_lib_dropped=n_dropped, anchor_via=anchor_via)}


#: 备用参校本重锚：equal 字占载体串的下限（比页钉位的 `pin_min_equal_frac`=0.15 严，防锚错页）。
REF2_MIN_EQUAL_FRAC = 0.5


def alt_refs(book, page: int | None = None) -> list[tuple[str, str]]:
    """册配置里的备用参校本 [(label 或 file, file)]：`references[1:]` 里非 `use: fill` 的，按列表顺序。
    给了 `page`（实际取用）时去掉页段点名的本（`_scoped_refs`）；不给（算指纹）时全列，点名的本内容变了照样过期。"""
    skip = _scoped_refs(book) if page is not None else frozenset()
    out = []
    for i, r in enumerate((getattr(book, "references", None) or [])[1:], 1):
        if i not in skip and isinstance(r, dict) and r.get("file") and r.get("use") != "fill":
            out.append((str(r.get("label") or r["file"]), r))
    return out


def _ref2_fallback(ctx, p: "AlignRefParams", page: int, slots: list[tuple]):
    """主参校本整页锚不上时，按 `references` 顺序换下一本重锚（`AlignRefParams.ref2_fingerprint`）。
    返回 `(labs, 备用本路径)` 或 None。每本走同一个 `label_page`（8-gram 投票判据与采信闸不变），另要 equal 字≥载体串的 `REF2_MIN_EQUAL_FRAC`；
    第一本过关的用。"""
    from ..clustering.align_label import label_page
    from ..utils.ref_script import reference_path
    for _label, ref in alt_refs(ctx.book, page):
        path = str(reference_path(ref))
        text = _corpus_text(path)
        if not text:
            continue
        labs, ok = label_page(str(page), slots, ctx.book.id, text, _corpus_index(path),
                              offset=None, max_replace_len=p.replace_max_len,
                              edge_relax=p.replace_edge_relax, conv_mask=_conv_mask(path) or None)
        if not ok:
            continue
        n_equal = sum(1 for lab in labs if lab.op == "equal")
        if n_equal < REF2_MIN_EQUAL_FRAC * max(1, len(slots)):
            continue
        return labs, path
    return None


#: 备用参校本补空：两本在都有字的格上同字率下限、至少几个共有格。
REF2_FILL_AGREE = 0.9
REF2_FILL_MIN_SHARED = 10


def _ref2_fill_gaps(ctx, p: "AlignRefParams", page: int, slots: list[tuple], labs: list):
    """`AlignRefParams.ref2_fill_gaps`：给主本没有对位字的格，用备用本重锚的结果补。返回 `(labs, 补进来的格 id 集)`。"""
    alt = _ref2_fallback(ctx, p, page, slots)
    if not alt:
        return labs, frozenset()
    alabs = alt[0]
    from ..clustering.variants import VariantMap
    fold = VariantMap.load().normalize_text      # 只归并同义异体（脉脈类没登记的、己已类形近异义的不并）
    have = {lab.instance_id: lab for lab in labs}
    shared = same = 0
    for lab in alabs:
        m = have.get(lab.instance_id)
        if m is not None:
            shared += 1
            same += int(fold(m.char or "") == fold(lab.char or ""))
    if shared < REF2_FILL_MIN_SHARED or same < REF2_FILL_AGREE * shared:
        return labs, frozenset()
    add = [lab for lab in alabs if lab.instance_id not in have]
    if not add:
        return labs, frozenset()
    return [*labs, *add], frozenset(lab.instance_id for lab in add)


def _pin_holds(labs: list, slots: list[tuple], p: "AlignRefParams") -> bool:
    """钉位后的对位是否靠谱：采信的 equal 字数占载体串长度的比例。"""
    n_equal = sum(1 for lab in labs if lab.op == "equal")
    return n_equal >= p.pin_min_equal_frac * max(1, len(slots))


def _raw_vote_clusters(text: str, index: dict[str, list[int]],
                       gram: int = GRAM) -> tuple[int | None, int, int]:
    """`align_eval.anchor_page_diag` 同一套投票核心，但不套 `MIN_VOTES` 提前
    返回——`AlignRefParams.uncontested_relax` 要看真实的次高票簇，
    `anchor_page_diag` 在 `n_votes < MIN_VOTES` 时直接返回 `runner_up=0`，
    那是占位值不是真算出来的（见该函数），不能拿来判「有没有竞争簇」。

    刻意不改 `anchor_page_diag` 本身——它是 `anchor_page`/`align_label`／
    `gold` 等一大票调用方共用的锚定核心，这里只加一个新的独立函数，
    `uncontested_relax` 缺省关时这个函数从不会被调用，零行为变化。

    返回 `(peak_offset, peak_votes, runner_up_votes)`；没有任何命中时
    `(None, 0, 0)`。
    """
    from collections import Counter

    from ..clustering.align_eval import POOL_RADIUS, index_lookup
    if len(text) < gram:
        return None, 0, 0
    votes: Counter[int] = Counter()
    n_grams = len(text) - gram + 1
    for i in range(n_grams):
        for pos in index_lookup(index, text[i:i + gram]):
            votes[pos - i] += 1
    if not votes:
        return None, 0, 0
    peak = votes.most_common(1)[0][0]
    near = [o for o in votes if abs(o - peak) <= POOL_RADIUS]
    peak_votes = sum(votes[o] for o in near)
    rest = {o: v for o, v in votes.items() if abs(o - peak) > POOL_RADIUS}
    runner_up = 0
    if rest:
        peak2 = max(rest, key=rest.get)
        runner_up = sum(v for o, v in rest.items() if abs(o - peak2) <= POOL_RADIUS)
    return min(near), peak_votes, runner_up


def merged_anchor(slots: list[tuple], index: dict[str, list[int]], gap: int,
                  gram: int = GRAM) -> int | None:
    """`AlignRefParams.anchor_merge_gap` 的锚定：最高票偏移 ±(gap+POOL_RADIUS) 内的票并成一簇，
    再过 `align_eval.anchor_page_diag` 同一套判据（绝对下限、占比或优势；次高票簇取窗口外的票）。
    过了返回簇内最小偏移，否则 None。"""
    from collections import Counter

    from ..clustering.align_eval import (MIN_DOMINANCE, MIN_VOTE_FRAC, MIN_VOTES,
                                         POOL_RADIUS, index_lookup)
    query = "".join(t[-1] for t in _norm_slots(slots))
    if len(query) < gram:
        return None
    reach = min(gap, WINDOW_PAD) + POOL_RADIUS
    votes: Counter[int] = Counter()
    n_grams = len(query) - gram + 1
    for i in range(n_grams):
        for pos in index_lookup(index, query[i:i + gram]):
            votes[pos - i] += 1
    if not votes:
        return None
    peak = votes.most_common(1)[0][0]
    near = [o for o in votes if abs(o - peak) <= reach]
    n_votes = sum(votes[o] for o in near)
    if n_votes < MIN_VOTES:
        return None
    rest = {o: v for o, v in votes.items() if abs(o - peak) > reach}
    runner_up = 0
    if rest:
        peak2 = max(rest, key=rest.get)
        runner_up = sum(v for o, v in rest.items() if abs(o - peak2) <= POOL_RADIUS)
    if n_votes / n_grams >= MIN_VOTE_FRAC or runner_up == 0 or n_votes >= MIN_DOMINANCE * runner_up:
        return min(near)
    return None


def _uncontested_fallback(book: str, page: int, slots: list[tuple], corpus: str,
                          index: dict[str, list[int]], p: "AlignRefParams",
                          ) -> list | None:
    """`AlignRefParams.uncontested_relax` 的兜底路径（模块头「低票兜底」一节）。

    只在**没有竞争簇**（`runner_up == 0`）且票数达到 `uncontested_min_votes`
    时才去算 difflib 命中率；命中率达标才收，否则 `None`（调用方退回原有的
    失败报告，不吞掉任何诊断信息）。返回的标签仍过
    `align_label.label_page` 同一套 `replace_len_gate`（`_labels_from_ops`
    直接复用，规则一字不改）。
    """
    import difflib

    norm = _norm_slots(slots)
    query = "".join(t[-1] for t in norm)
    offset, peak_votes, runner_up = _raw_vote_clusters(query, index)
    if offset is None or runner_up != 0 or peak_votes < p.uncontested_min_votes:
        return None
    lo = max(0, offset)
    hi = min(len(corpus), offset + len(query) + WINDOW_PAD)
    window = corpus[lo:hi].replace("\n", "")  # 同 `align_label.align_ops`：清洗语料换行
    sm = difflib.SequenceMatcher(None, query, window, autojunk=False)
    equal = sum(b.size for b in sm.get_matching_blocks())
    if not query or equal / len(query) < p.uncontested_min_equal_frac:
        return None
    labs = _labels_from_ops(book, page, norm, sm.get_opcodes(), window)
    return labs or None


def _neighbor_fallback(ctx, p: "AlignRefParams", page: int, slots: list[tuple], corpus: str,
                       index: dict[str, list[int]]) -> list | None:
    """`AlignRefParams.anchor_neighbor` 的兜底路径（参数注释里有做法与实测）。
    返回 `label_page` 的标签列表；弃权返回 `None`（调用方照旧报原有的锚定失败）。"""
    import difflib

    from ..clustering.align_eval import anchor_page
    from ..clustering.align_label import label_page

    def query_of(nb: int) -> str | None:
        if _ref_kind(ctx.book, nb) == "none":    # 只有无参照的邻页不能推；整篇文本（text）的页照样按字序外推
            return None
        m = _opt(ctx, "glyph_match", nb)
        m = agree_unsure(m)
        if m is None:
            return None
        rare = topk_src_map(ctx, nb, p.rare_topk, p.read_3c) if p.rare_topk else None
        sl = slots_from_evidence(m, None, rare)
        return "".join(t[-1] for t in _norm_slots(sl))

    query = "".join(t[-1] for t in _norm_slots(slots))
    if len(query) < p.neighbor_min_len:
        return None
    est: list[float] = []
    for sign in (-1, 1):                     # 前一侧、后一侧各取最近的已锚页
        acc = 0
        for d in range(1, p.anchor_neighbor + 1):
            nb = page + sign * d
            q = query_of(nb)
            if q is None:
                break                         # 中间有读不到的页：长度不明，这一侧不推
            off = anchor_page(q, index)
            if off is not None:
                if sign < 0:                  # 前页起点 + 前页起 ~ 本页前一页的载体串字数
                    est.append(off + acc + len(q))
                else:                         # 后页起点 − 本页字数 − 中间页字数
                    est.append(off - acc - len(query))
                break
            acc += len(q)
    if not est:
        return None
    if len(est) == 2 and abs(est[0] - est[1]) > p.neighbor_max_spread:
        return None
    exp = int(round(sum(est) / len(est)))
    reach = int(abs(est[0] - est[-1]) / 2) + 30
    best_eq, best_off = -1, None
    for off in sorted(range(exp - reach, exp + reach + 1), key=lambda o: abs(o - exp)):
        if off < 0 or off >= len(corpus):
            continue
        win = corpus[off:off + len(query) + 20].replace("\n", "")
        sm = difflib.SequenceMatcher(None, query, win, autojunk=False)
        eq = sum(b.size for b in sm.get_matching_blocks())
        if eq > best_eq:                       # 并列取离预测点近的（按距离排好了序）
            best_eq, best_off = eq, off
    if best_off is None or best_eq / len(query) < p.neighbor_min_frac:
        return None
    labs, ok = label_page(str(page), slots, ctx.book.id, corpus, index, offset=best_off,
                          max_replace_len=p.replace_max_len, edge_relax=p.replace_edge_relax,
                          conv_mask=_conv_mask(p.corpus) or None)
    return labs if ok and labs else None


def _refs_key(refs: list[dict]) -> tuple:
    """`book.references`（`list[dict]`，不可哈希）→ 按内容去重的可哈希键，
    供 `_witnesses_for_book` 缓存——同 `_corpus_text`/`_corpus_index` 的道理，
    避免每页都重读一遍语料、重建两套 ngram 索引（270 万字级语料实测单页
    要花 5~6 秒，12 页跑批里页页都花这个钱）。

    ⚠️ `file` 必须换成 `corpus_path()` 解析后的**绝对路径**再进键，不能留
    裸文件名：控制台一个进程同时服务多个标签页、各自 `GUJI_WORKSPACE` 不同
    （`core.workspace._WORKSPACE_OVERRIDE`），四庫十册的 `references` 又几乎
    都写同一批文件名——裸文件名当键会让不同工作区的证人在缓存里互相串号，
    与 `_corpus_text`/`_corpus_index` 按（已解析）路径缓存是同一个道理，只是
    那两个函数的调用方本来就只传解析过的路径，这里的输入是 yaml 里的裸名，
    必须自己先解析。（缓存按路径不按内容——同一路径中途换内容不会失效，
    这点与 `_corpus_text` 等价，不是新引入的限制。）
    """
    resolved = []
    for r in (refs or []):
        item = dict(r)
        if item.get("file"):
            from ..utils.ref_script import reference_path
            item["file"] = str(reference_path(item))   # 简体本换成转繁副本的路径（繁体本不变）
        resolved.append(tuple(sorted(item.items())))
    return tuple(resolved)


@lru_cache(maxsize=8)
def _witnesses_for_book_cached(refs_key: tuple) -> tuple:
    from ..report.witness import load_witnesses
    specs = [dict(items) for items in refs_key]
    return tuple(load_witnesses(specs))


def _witnesses_for_book(book) -> list:
    """`book.references` → 按 `accuracy` 排序的证人列表（复用 `report.witness.load_witnesses`，
    最高质量在前）。空 `references` 时退回单一默认证人（光盘版），与 legacy 的
    `DEFAULT_CORPUS` 是同一份文件。结果按 `references` 内容缓存，见 `_refs_key`。"""
    return list(_witnesses_for_book_cached(_refs_key(book.references)))


@lru_cache(maxsize=8)
def _witness_norm_index(text_norm: str):
    """证人归一文本的 ngram 索引，按内容缓存——同 `_corpus_index` 的道理，
    避免每页都重建一次（270 万字级语料重建一次要花得上秒级）。"""
    from ..clustering.align_eval import build_ngram_index
    return build_ngram_index(text_norm)


def _norm_slots(slots: list[tuple]) -> list[tuple]:
    """`(col, slot, [sub,] char)` → `(col, slot, sub, char)`，与
    `clustering.align_label.align_ops` 的 `norm` 构造逐字相同（一处逻辑两份
    必须一致，否则多证人策略与 legacy 对「这一批字位是什么」的理解会岔开）。"""
    return [(t[0], t[1], (t[2] or "") if len(t) > 3 else "", t[-1]) for t in slots]


def _witness_align(query: str, w, *, normalize: bool, window_pad: int = WINDOW_PAD):
    """单个证人上锚定 + `difflib`（模块头「多证人合并」一节）。

    `normalize=True`：锚定与对齐都在异体归一字符流（`VariantMap.normalize_text`）
    上比——它是逐字映射、不改变长度，位置与证人原文一一对应，所以取字仍从
    `w.text`（原文）切，不会把归一目标字写进 `align_char`。`normalize=False`
    就是 legacy 那套原始字形比较，只是换了证人来源（`majority_vote` 用这个，
    避免把「多证人」和「归一比较」两个变量搅在一起，三种策略才能分开验收）。

    返回 `(result, diag)`：`result` 是 `(ops, window_original, offset)` 或
    `None`（锚不上，看 `diag` 判据明细）。
    """
    import difflib

    from ..clustering.align_eval import anchor_page_diag
    if normalize:
        from ..clustering.variants import VariantMap
        q = VariantMap.load().normalize_text(query)
        base_cmp = w.text_norm
        index = _witness_norm_index(base_cmp)
    else:
        q = query
        base_cmp = w.text
        index = w.index
    diag = anchor_page_diag(q, index)
    if diag.offset is None:
        return None, diag
    lo = max(0, diag.offset)
    hi = min(len(base_cmp), diag.offset + len(q) + window_pad)
    window_cmp = base_cmp[lo:hi]
    sm = difflib.SequenceMatcher(None, q, window_cmp, autojunk=False)
    window_original = w.text[lo:hi]
    return (sm.get_opcodes(), window_original, diag.offset), diag


def _labels_from_ops(book: str, page: int, norm: list[tuple], ops: list[tuple],
                     window: str) -> list:
    """`align_label.label_page` 同一段过闸逻辑（`equal` 全收；等长 `replace`
    段长 ≤3 且被 `equal` 夹住才收，见 `align_label.replace_len_gate`）搬来给
    多证人策略复用——规则一字不改，只是输入换成某个证人自己的 `ops`/`window`。
    返回 `AlignedLabel` 列表，字段与 legacy 路径完全一致，下游（`lib_gate`／
    `AlignRec` 转换）不用区分策略。"""
    from ..clustering.align_label import AlignedLabel, replace_len_gate
    out = []
    for n, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "equal":
            pass
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            if not replace_len_gate(ops, n):
                continue
        else:
            continue
        for k in range(i2 - i1):
            col, idx, sub, hyp = norm[i1 + k]
            gold = window[j1 + k]
            out.append(AlignedLabel(f"{book}:{page}:{col}:{idx}{sub}", str(page),
                                    gold, hyp, tag, i2 - i1))
    return out


def _majority_vote_labels(book: str, page: int, norm: list[tuple], query: str,
                          witnesses: list) -> list | None:
    """`references` 每家证人各自锚定 + 过闸（原始字形比较，`normalize=False`），
    逐字位在锚定成功的证人里按 `accuracy` 加权多数表决；只有一家覆盖的字位
    直接用它，别的证人在这一位缺席不算票。返回 `None` 表示没有任何一家证人
    锚上这一页——`_run_multi_witness` 据此报「未锚定」。
    """
    from collections import Counter, defaultdict

    per_slot: dict[tuple, list[tuple]] = defaultdict(list)   # (col, tail) -> [(lab, rank), ...]
    any_anchored = False
    for w in witnesses:
        result, _diag = _witness_align(query, w, normalize=False)
        if result is None:
            continue
        any_anchored = True
        ops, window, _offset = result
        for lab in _labels_from_ops(book, page, norm, ops, window):
            _, _, col, tail = lab.instance_id.split(":")
            per_slot[(col, tail)].append((lab, w.rank))
    if not any_anchored:
        return None

    out = []
    for entries in per_slot.values():
        if len(entries) == 1:
            out.append(entries[0][0])
            continue
        votes = Counter(lab.char for lab, _rank in entries)
        top = max(votes.values())
        tied = [c for c, n in votes.items() if n == top]
        if len(tied) == 1:
            winner_char = tied[0]
        else:
            # 票数并列（含「两家证人各给一票、谁都不占多数」的常态）：
            # 取质量 rank 最高的那家给的字。
            winner_char = max((e for e in entries if e[0].char in tied),
                              key=lambda e: e[1])[0].char
        supporting = [lab for lab, _rank in entries if lab.char == winner_char]
        out.append(max(supporting, key=lambda lab: (lab.op == "equal", lab.op_run)))
    return out


#: 册配置 `reference_profile` 声明无参照的页，`PageAlignRef.note`（A31 定的措辞；机器认 `ref_kind`）
REF_NONE_NOTE = "本页无参照（配置）"
#: `AlignRefParams.edge_noref` 认定的卷首尾无参照页（参校本不含这页）的 note 前缀；机器认 `ref_kind="none"`
REF_EDGE_NOTE = "本页无参照（卷首尾，参校本不含）"


def _edge_noref(ctx, p: "AlignRefParams", page: int, ar) -> bool:
    """`AlignRefParams.edge_noref`：本页是否落在参校本覆盖范围之外（卷首序跋凡例目录／卷末跋）。

    只在本页「一个 n-gram 都没命中、没有任何对位字／坐标字」时才查；查法：按常规 8-gram 判据（`anchor_page`）逐页看别的页能否锚上
    （结果按页缓存在 ctx 上，同一册只算一次），本页一侧一页也锚不上而另一侧有页锚得上，才算范围之外。
    整册一页都锚不上（语料根本没配好）不认，保持原来的报错口径。"""
    if ar.anchored or ar.chars or ar.coord or ar.ref_kind or ar.ref_unreadable:
        return False
    note = str(ar.note or "")
    if not (note.startswith("8-gram 锚定失败") or note.startswith("候选太少")):
        return False
    if ar.n_votes:
        return False
    memo = getattr(ctx, "_edge_anchor_memo", None)
    if memo is None:
        memo = ctx._edge_anchor_memo = {}
    try:
        pages = sorted(int(k[1:]) for k in ctx.store.keys(ctx.book.id, "glyph_match"))
    except Exception:
        return False
    corpus_index = _corpus_index(p.corpus)

    def anchorable(nb: int) -> bool:
        if nb in memo:
            return memo[nb]
        from ..clustering.align_eval import anchor_page
        m = _opt(ctx, "glyph_match", nb)
        m = agree_unsure(m)
        ok = False
        if m is not None:
            rare = topk_src_map(ctx, nb, p.rare_topk, p.read_3c) if p.rare_topk else None
            q = "".join(t[-1] for t in _norm_slots(slots_from_evidence(m, None, rare)))
            ok = bool(q) and anchor_page(q, corpus_index) is not None
        memo[nb] = ok
        return ok

    before = [k for k in pages if k < page]
    after = [k for k in pages if k > page]
    if not any(anchorable(k) for k in after):
        return bool(before) and any(anchorable(k) for k in reversed(before))
    return not any(anchorable(k) for k in before)


#: 声明为不分行全文（text）的页不做坐标对位时的 `coord_note`
REF_TEXT_COORD_NOTE = "参照不分列（配置），不做坐标对位"


def _none_cols(book, page: int) -> frozenset:
    """册配置 `reference_profile` 列级 none 段在本页声明的无参照列（2026-11-28 脉经第 2 册缺文小注）；没有＝空。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return frozenset()
    return prof.none_cols(page)


def _strip_none_cols(ar, cols: frozenset) -> None:
    """声明无参照的列：去掉这些列的对位字、坐标对位与提示，记 `none_cols`（下游 manager 按格认「参照缺是设计」）。"""
    def keep(rec):
        return int(rec.col) not in cols
    ar.chars = [c for c in ar.chars if keep(c)]
    ar.coord = [c for c in ar.coord if keep(c)]
    ar.coord_cols = [c for c in ar.coord_cols if int(c) not in cols]
    ar.coord_conflict_ids = [i for i in ar.coord_conflict_ids if _id_col(i) not in cols]
    ar.ref_hint = {k: v for k, v in ar.ref_hint.items() if _id_col(k) not in cols}
    ar.col_ref_len = {k: v for k, v in ar.col_ref_len.items() if int(k) not in cols}
    if ar.alt_draft is not None:
        ar.alt_draft.chars = [c for c in ar.alt_draft.chars if keep(c)]
        ar.alt_draft.coord = [c for c in ar.alt_draft.coord if keep(c)]
        ar.alt_draft.coord_cols = [c for c in ar.alt_draft.coord_cols if int(c) not in cols]
    ar.none_cols = sorted(cols)


def _ref_kind(book, page: int) -> str:
    """册配置 `reference_profile` 里本页的参照形态：`"none"`／`"text"`；column 与未声明给 `""`（＝今天的行为）。
    本页用哪一份参校本看 `_page_ref`。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return ""
    k = prof.kind_of(page)
    if k == "none":
        return "none"
    return "text" if k == "text" else ""


def _page_ref(book, page: int) -> dict | None:
    """本页用的参校本，只在它**不是** `references[0]` 时给（`reference_profile` 页段的 `ref:`）；其余 None＝照旧用主本。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return None
    ri = prof.ref_index(page)
    refs = getattr(book, "references", None) or []
    return refs[ri] if ri and ri < len(refs) else None


def _scoped_refs(book) -> frozenset[int]:
    """被页段 `ref:` 点名的参校本下标（不含 0）：只在自己的页段用，别的页不拿它当备用本。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return frozenset()
    return frozenset(s.ref for s in prof.segments if s.ref)


def _page_corpus_params(p, ctx, page: int):
    """`_with_book_corpus` 再按页换本：页段点了别的参校本就把语料换成那一份。`--params corpus=…` 显式给的不换。"""
    p = _with_book_corpus(p, ctx)
    ref = _page_ref(ctx.book, page)
    if ref is None or p.corpus != book_corpus(ctx.book.id):
        return p
    from ..utils.ref_script import reference_path
    return type(p)(**{**p.model_dump(), "corpus": str(reference_path(ref)), "corpus_fingerprint": ""})


def _run_multi_witness(ctx: RunContext, p: AlignRefParams, page: int,
                       match: PageMatch | None, ocr: PageOcr | None,
                       rare: dict[str, list[str]] | None = None) -> PageAlignRef:
    """`witness_strategy in ("normalize", "majority_vote")` 的产出路径
    （模块头「多证人合并」一节）。与 legacy 路径共享下游处理（库证据闸 →
    `AlignRec`），只是锚定/对齐这一段换成多证人版本。
    """
    witnesses = _witnesses_for_book(ctx.book)
    if not witnesses:
        return PageAlignRef(page=page, anchored=False,
                            corpus_fingerprint=p.witness_fingerprint,
                            witness_strategy=p.witness_strategy,
                            note="未配置证人")
    slots = slots_from_evidence(match, ocr, rare)
    if len(slots) < 12:
        return PageAlignRef(page=page, anchored=False,
                            corpus_fingerprint=p.witness_fingerprint,
                            witness_strategy=p.witness_strategy, n_witnesses=len(witnesses),
                            note=f"候选太少（{len(slots)}），锚不住")
    norm = _norm_slots(slots)
    query = "".join(t[-1] for t in norm)

    if p.witness_strategy == "normalize":
        best = witnesses[0]
        result, diag = _witness_align(query, best, normalize=True)
        if result is None:
            return PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.witness_fingerprint,
                witness_strategy=p.witness_strategy, n_witnesses=len(witnesses),
                note=(f"8-gram 锚定失败（证人：{best.label}）：{diag.reason}"
                      if diag.reason else "8-gram 锚定失败"),
                n_grams=diag.n_grams, n_votes=diag.n_votes,
                vote_frac=diag.vote_frac, dominance=diag.dominance)
        ops, window, _offset = result
        labs = _labels_from_ops(ctx.book.id, page, norm, ops, window)
    elif p.witness_strategy == "majority_vote":
        labs = _majority_vote_labels(ctx.book.id, page, norm, query, witnesses)
        if labs is None:
            _, diag = _witness_align(query, witnesses[0], normalize=False)
            return PageAlignRef(
                page=page, anchored=False, corpus_fingerprint=p.witness_fingerprint,
                witness_strategy=p.witness_strategy, n_witnesses=len(witnesses),
                note=(f"8-gram 锚定失败（{len(witnesses)} 家证人都没锚上，以 "
                      f"{witnesses[0].label} 的判据为例）：{diag.reason}"
                      if diag.reason else "8-gram 锚定失败"),
                n_grams=diag.n_grams, n_votes=diag.n_votes,
                vote_frac=diag.vote_frac, dominance=diag.dominance)
    else:
        raise ValueError(f"未知的 witness_strategy: {p.witness_strategy!r}")

    n_dropped = 0
    if match is not None:
        labs, n_dropped = lib_gate(labs, match, p.lib_cov_min, near=p.lib_gate_near)
    chars = [AlignRec(id=lab.instance_id, col=_col_of(lab.instance_id),
                      slot=_slot_of(lab.instance_id), sub=_sub_of(lab.instance_id),
                      align_char=lab.char, align_op=lab.op, ref_run=lab.op_run, conv=lab.conv)
             for lab in labs]
    return PageAlignRef(
        page=page, anchored=True, corpus_fingerprint=p.witness_fingerprint,
        witness_strategy=p.witness_strategy, n_witnesses=len(witnesses),
        chars=chars, n_lib_dropped=n_dropped)


def lib_char_of(m) -> str | None:
    """库对这一格认的字：same 档取 `char`，否则取候选首位。"""
    if m is None:
        return None
    if m.char:
        return m.char
    return m.candidates[0][0] if m.candidates else None


def _same_group(a: str, b: str) -> bool:
    """a、b 同属某个注册字组（异体或形近）。"""
    from ..groups.registry import groups_of
    return bool({g.id for g in groups_of(a)} & {g.id for g in groups_of(b)})


def _same_group_near(a: str, b: str) -> bool:
    """`_same_group` ＋ 形近字组登记表（near_registry，含 p: 单立字对如 主／王）。`lib_gate_near` 用：库 cov 饱和时两个形近字抢首位，
    不算库与整理本在这一位「真的不同」（CV3 2026-12-16，三国志 06 王／主）。"""
    from ..groups import wenyi as _wy
    if any(a in cs and b in cs for cs in _wy.groups().values()):
        return False          # 文意组（千干、日曰、未末…）按上下文判，不当「库首位饱和噪声」放过（CV3 12-22 文意判 16:107:2:9 千→干 放错）；先于 _same_group：千干也在 zy 组里
    # 12-22（CV3 全唐文 063 小测）：只认形近（near）类，异体对（眞真、歲嵗、𠕋冊…）不算——异体是同字异形，库认哪一形就是哪一形，
    # 不能当「库首位饱和噪声」放过去让整理本字顶替（刻形丢了）。注册表里 kind=="variant" 的组与登记表 type=="variant" 的组都排除。
    # 2026-12-28 起按对问（`pair_type`，含注册组）：近形组里混着的异体对（愼慎、賓賔）也不算。
    from ..groups import near_registry as _nr
    return _nr.load().pair_type(a, b) == "near"


def edge_corroborate(labs: list, match: PageMatch | None) -> list:
    """页边段放宽收的参照字（`AlignedLabel.edge`）要库证据佐证才留（2026-12-04）：

    库认的字与参照字相同、互为异体、同属注册字组、在字对关系表里（`look_alike`），或参照字在库候选里。
    页边位置只靠一侧 equal 站着，全唐文 031–060 扫下来页边收的 413 格里约 80 格（版心「欽定全」、
    下一页开头的字配给本页末尾杂墨格之类）与库证据毫无关系，就是位置错了，这一闸把它们挡掉。
    没有识字产物时页边字一律不留。"""
    if not any(getattr(lab, "edge", False) for lab in labs):
        return labs
    from ..variants import are_variants, look_alike
    mrec = {r.id: r for cc in match.columns for r in cc.chars} if match is not None else {}
    out = []
    for lab in labs:
        if getattr(lab, "edge", False):
            m = mrec.get(lab.instance_id)
            x = lib_char_of(m)
            ok = x is not None and (x == lab.char or are_variants(x, lab.char) or _same_group(x, lab.char)
                                    or look_alike(x, lab.char)
                                    or lab.char in {c[0] for c in (m.candidates or [])})
            if not ok:
                continue
        out.append(lab)
    return out


def lib_gate(labs: list, match: PageMatch, cov_min: float, near: bool = False) -> tuple[list, int]:
    """replace 位的库证据闸（模块头 2026-09-22）。

    库以 cov ≥ `cov_min` 认下这一格是 X、而整理本给的 gold 既不是 X 也不是 X 的异体
    → 整理本与刻本在这一位真的不同，不采信。equal 位不动（gold == 载体，闸无从谈起）。
    """
    from ..variants import are_variants
    mrec = {r.id: r for cc in match.columns for r in cc.chars}
    out, dropped = [], 0
    for lab in labs:
        if lab.op == "replace":
            m = mrec.get(lab.instance_id)
            x = lib_char_of(m)
            if m is not None and x and m.cov >= cov_min and x != lab.char \
                    and not are_variants(x, lab.char) and not (near and _same_group_near(x, lab.char)):
                dropped += 1
                continue
        out.append(lab)
    return out, dropped


def _col_of(instance_id: str) -> int:
    return int(instance_id.split(":")[2])


def _slot_of(instance_id: str) -> int:
    from .align_ref_coord import cell_slot_sub        # 子列 0–2 个字母（嵌套小注 `18aa`），不要再写单字母口径
    return cell_slot_sub(instance_id)[0]


def _sub_of(instance_id: str) -> str | None:
    from .align_ref_coord import cell_slot_sub
    return cell_slot_sub(instance_id)[1] or None


def align_ref_summary(book_id: str, pages: list[int] | None = None,
                      store=None) -> dict:
    """逐页汇总 `align_ref` 的锚定情况——控制台 5-d 面板/人工排查用，不用
    再像本次一样临时写脚本复算判据卡在哪。风格照抄 `gates.query.gate_summary`，
    但不进 `GATES` 表：`align_ref` 不是闸（不拦截，四路证据里任一路缺席只
    降级不阻塞，见 `Step5-字符识别/README.md`），是证据可用性上报。
    """
    from ..core.book import load_book
    from ..core.spec import page_key
    from ..products.store import ProductStore

    store = store or ProductStore()
    book = load_book(book_id)
    pages = pages if pages is not None else book.all_pages()
    rows: list[dict] = []
    n_anchored = 0
    for pg in pages:
        ar: PageAlignRef | None = store.read(book_id, "align_ref", page_key(pg), "align_ref")
        if ar is None:
            rows.append({"page": pg, "status": "missing"})
            continue
        if ar.anchored:
            n_anchored += 1
            rows.append({"page": pg, "status": "anchored", "n_chars": len(ar.chars)})
            continue
        rows.append({
            "page": pg, "status": "not_anchored", "note": ar.note,
            "n_grams": ar.n_grams, "n_votes": ar.n_votes,
            "vote_frac": ar.vote_frac, "dominance": ar.dominance,
        })
    n_pages = len(rows)
    n_missing = sum(1 for r in rows if r["status"] == "missing")
    return {
        "pages": rows,
        "n_pages": n_pages, "n_anchored": n_anchored, "n_missing": n_missing,
        "n_not_anchored": n_pages - n_anchored - n_missing,
    }


# ── 按坐标对位（overview#195，算法见 `steps/align_ref_coord` 模块头）────────
def _coord_enabled(p: "AlignRefParams", book) -> bool:
    if p.coord == "off" or p.witness_strategy != "legacy":
        return False
    if p.coord == "on":
        return True
    from ..core.ref_profile import ref_is_column
    refs = getattr(book, "references", None) or []
    ref = refs[0] if refs else None
    if len(refs) > 1 and _scoped_refs(book):       # 页段换了本：按本页实际那份判
        from ..utils.ref_script import reference_path
        ref = next((r for r in refs if str(reference_path(r)) == p.corpus), ref)
    if ref and ref_is_column(ref):
        return True
    return _corpus_line_is_column(p.corpus, int(getattr(book, "chars_per_line", None) or 0))


@lru_cache(maxsize=8)
def _corpus_line_is_column(path: str, cap: int) -> bool:
    """语料是不是逐列分行的：≥95% 的非空行字位数 ≤ cap+1（+1 容抬头）。"""
    if cap <= 0:
        return False
    from .align_ref_coord import ref_lines
    lines, _ = ref_lines(path)
    if len(lines) < 100:
        return False
    if any(ln.leaf_start for ln in lines[:50]):
        return True                     # 逐列本（`#@` 半叶头）
    ok = sum(1 for ln in lines if ln.n <= cap + 1)
    return ok >= 0.95 * len(lines)


def _page_carriers(match, ocr, rare):
    carrier = carrier_fn(match, ocr, rare)
    cols = [cc for cc in sorted(match.columns, key=lambda c: c.col) if cc.ok and cc.chars and not is_table_col(cc.col)]
    return carrier, cols, [(cc.col, "".join(carrier(r.id) or "" for r in sort_by_reading(cc.chars)))
                           for cc in cols]


def _locate(carriers, lines, starts, text: str, corpus: str, grid: bool):
    """载体串 → 整理本里的页映射 `PageMap`；定不了位置返回 (None, 原因)。"""
    from . import align_ref_coord as C
    query = "".join(c for _col, c in carriers)
    off, votes, _ru = _raw_vote_clusters(query, _corpus_index(corpus))
    if off is None or votes < 2:
        off, votes = C.scan_offset(query, text)
    if off is None:
        return None, "定不了页在整理本里的位置（8-gram/4-gram 都没命中）"
    l0 = C.line_at(starts, max(0, off))
    win = C.COORD_WINDOW_LINES + (9 if grid else 0)
    pm = C.map_columns(carriers, lines, l0 - win, l0 + len(carriers) + win, grid=grid)
    return (pm, "") if pm.base is not None else (None, pm.note)


def _pin_map(carriers, lines, base: int, row_offset: int = 0, over_leaf: bool = False):
    """页钉位 → `PageMap`：第 c 列对半叶头后第 c−1+`row_offset` 行（逐列本空列也留一行），不出本半叶
    （`row_offset≠0` 时半叶的行区间随之整体挪 `row_offset` 行，可跨到邻半叶）。
    每列仍过 `map_columns` 同一道保险：这一列明显更像别的行就不认。
    `over_leaf`（`coord_col_shift`）：拆页多带进邻叶一列的页，那一列按顺延的行看字，字对上了就照它对；
    对不上的（页边裁剩半列、版心）仍记 `past_leaf`。"""
    from . import align_ref_coord as C
    heads = [i for i, ln in enumerate(lines) if ln.leaf_start]
    nxt = next((h for h in heads if h > base), len(lines)) + row_offset
    out = C.PageMap(base, note=f"页钉位（半叶头第 {base} 行" + (f"，行偏移 {row_offset:+d}" if row_offset else "") + "）")
    for col, c in carriers:
        li = base + col - 1 + row_offset
        if li < 0:
            continue
        if li >= nxt and not (over_leaf and li < len(lines)):
            out.past_leaf.append(col)
            continue
        own = C.line_sim(c, lines[li])
        other = max((C.line_sim(c, lines[l2]) for l2 in range(max(0, base - 9), min(len(lines), base + 18))
                     if l2 != li), default=0)
        if li >= nxt and not (own >= C.COORD_OVER_LEAF_SIM and own >= 2 * other):
            out.past_leaf.append(col)
            continue
        if other >= own + 3 and other >= 2 * max(own, 1):
            continue
        out.col_line[col] = li
    return out


def _neighbor_map(carriers, lines, starts, text: str, corpus: str, neighbors):
    """`coord_neighbor`：邻页定位成功 → 本页的 `PageMap`（逐列本，第 c 列对半叶起点 + c − 1 行）。

    后一页（dp=+1）的半叶起点往前数一个半叶头，前一页（dp=−1）往后数一个。列与行的对应不再投票
    （本页载体是乱码，票数本来就没意义），只留 `map_columns` 那道「这一列明显更像别的行」的保险。"""
    from . import align_ref_coord as C
    heads = [i for i, ln in enumerate(lines) if ln.leaf_start]
    for dp, m, r in neighbors():
        _c, _cols, nb_car = _page_carriers(m, None, r)
        pm, _why = _locate(nb_car, lines, starts, text, corpus, grid=True)
        if pm is None or not lines[pm.base].leaf_start:
            continue
        k = heads.index(pm.base) - dp
        if not 0 <= k < len(heads):
            continue
        base = heads[k]
        out = C.PageMap(base, note=f"邻页定位（{'后' if dp > 0 else '前'}一页，半叶头第 {base} 行）")
        for col, c in carriers:
            li = base + col - 1
            if li >= len(lines) or (k + 1 < len(heads) and li >= heads[k + 1]):
                out.past_leaf.append(col)
                continue
            own = C.line_sim(c, lines[li])
            other = max((C.line_sim(c, lines[l2]) for l2 in range(max(0, base - 9), min(len(lines), base + 18))
                         if l2 != li), default=0)
            if other >= own + 3 and other >= 2 * max(own, 1):
                continue
            out.col_line[col] = li
        return out
    return None


ALT_MIN_GAIN = 4          # 备选切法拿到坐标字的格数，至少比现役「坐标字格数、8-gram 对位 equal 格数」两者的大者多这么多格才换
ALT_MIN_FRAC = 0.5        # 且至少占备选切法这一列有字块的格数的这么多
# 分母取备选切法自己切出的字格数、不取整理本这一行的字数（2026-11-03 定，A22 评审问）：
# 覆盖数是在这些格上量的；整理本一行可能跨半叶、带缺字，用它做分母会把「切得对但行长」的列判成覆盖不足。


ALT_MAX_SHIFT = 3         # 备选切法里「机器载体字＝参校本同行邻格的字」有这么多格就不换（格网错了一格）


def _shifted(res: PageAlignRef, carrier, col: int) -> int:
    """一列里机器载体字 ≠ 本格坐标字、却等于同一行（a／b／整行）上一格或下一格坐标字的格数。

    备选格网（不带先验）在夹注短行多切一格、把一字劈成两格时，后面整段错一格：坐标对位照样
    配满（覆盖数好看），机器认出的字却整段等于参校本的邻格字。第 7 轮 06:45:8、02:12:6
    各 10 格这样，换列后待审各 +12、+14；125 页 A/B 里挑中的 15 列全是 0。"""
    ref = {(r.slot, r.sub): r.ref_char for r in res.coord if r.col == col and r.ref_char}
    n = 0
    for r in res.coord:
        if r.col != col or not r.ref_char:
            continue
        t = carrier(r.id)
        if t and t != r.ref_char and t in (ref.get((r.slot - 1, r.sub)), ref.get((r.slot + 1, r.sub))):
            n += 1
    return n


def _covered(res: PageAlignRef, col: int) -> int:
    """一列里拿到坐标字（整理本非空）的格数。"""
    return sum(1 for r in res.coord if r.col == col and r.ref_char)


def _agree(res: PageAlignRef, carrier, match, col: int) -> int:
    """一列里有字形证据的坐标字格数：坐标字＝机器载体字（`carrier_fn`），或在这一格库匹配
    前 `COORD_DP_TOPK` 名候选里（与 `coord_dp` 收格同一口径）。"""
    from .align_ref_coord import COORD_DP_TOPK
    top = {r.id: {c for c, _s in (r.candidates or [])[:COORD_DP_TOPK]}
           for cc in match.columns if cc.col == col for r in cc.chars}
    return sum(1 for r in res.coord if r.col == col and r.ref_char
               and (carrier(r.id) == r.ref_char or r.ref_char in top.get(r.id, ())))


def _stroke_admit(p, match, cells_of):
    """笔画归属的备选列（row_segment `stroke_moves`，列旗 `stroke_move`）只能由准入后按整理本挑。书没开 `alt_select: admit` 时：
    本页的备选全是这一种 → 本页按 admit 走；还有别的备选 → 别的照书的设置挑，这一种不看。返回 (参数, 匹配)。"""
    if match is None or not match.alt_columns or p.alt_select == "admit":
        return p, match
    strokes = {(c.col, alt_id_of(c)) for c in getattr(cells_of(), "alt_columns", None) or []
               if any(str(f).startswith("stroke_move") for f in c.flags or [])}
    rest = [c for c in match.alt_columns if (c.col, alt_id_of(c)) not in strokes]
    if not rest:
        return p.model_copy(update={"alt_select": "admit"}), match
    return p, (match.model_copy(update={"alt_columns": rest}) if len(rest) < len(match.alt_columns) else match)


def _more_alt_ids(match, cells) -> list[str]:
    """match 与 cells 都有的 a2 起的备选份（一列多份备选 `alt_k`）：['a2', 'a3', …]；没有（单份备选）为空。"""
    have = {a for a, _ in alt_groups(match.alt_columns)} & {a for a, _ in alt_groups(cells.alt_columns)}
    return [a for a, _ in alt_groups(match.alt_columns) if a != "a1" and a in have]


def _choose_alt(res: PageAlignRef, book: str, page: int, match, ocr, rare, cells, p, alt_id: str = "a1") -> None:
    """row_segment `alt_cut` 的备选切法：两种切法都裁过、都过了库匹配，这里按列挑一种
    （第 7 轮设计，见 doc/design 与 open-guji-cv PR 说明）。

    备选列在一份草稿上重做坐标对位（`with_alt` 视图，草稿去掉这些列的现役对位字，免得
    现役对位按旧切法的格号去比）。换列要三条都成立：备选切法拿到坐标字的格数 ≥ 现役 +
    `ALT_MIN_GAIN`，也比现役 8-gram 对位（`chars`）equal 的格数多这么多（现役对位已经和整理本逐字对上
    的列不是切错的列；第 7 轮 125 页 A/B：只比坐标字格数时换的 20 列里 3 列变差，04:10:3、02:185:8、
    03:90:3 都是现役 equal 格数远高于坐标字格数）；
    ≥ 这一列字数 × `ALT_MIN_FRAC`；有字形证据的坐标字格数（`_agree`）不比现役少。另外，备选切法里整段错一格的
    （`_shifted` ≥ `ALT_MAX_SHIFT`）一律不换。换了的列：坐标字、退回原因、冲突格都换成备选那份，
    现役 `chars` 里这一列的字删掉（格号已不对应），列号记进 `alt_cols`，下游
    （seed_admit 等）读这一列一律改读 `alt_columns`。没换的备选列不进任何下游。"""
    cols = sorted({c.col for c in match.alt_columns if alt_id_of(c) == alt_id}
                  & {c.col for c in cells.alt_columns if alt_id_of(c) == alt_id})
    if not cols:
        return
    cset = set(cols)
    draft = res.model_copy(deep=True, update={
        "chars": [c for c in res.chars if c.col not in cset],
        "coord": [], "coord_cols": [], "coord_fallback": {}, "coord_note": "",
        "coord_conflict_ids": []})
    rare_alt = ({k: v for k, v in rare.items() if _id_col(k) not in cset} if rare else rare)
    attach_coord(draft, book, page, match.with_alt(cols, alt_id), ocr, rare_alt, cells.with_alt(cols, alt_id),
                 p.corpus, title_formula=p.coord_title_formula,
                 pin_line=(page_pin(p, book, page) or (None, None))[1],
                 pin_row_offset=page_pin_row_offset(p, book, page),
                 col_shift=p.coord_col_shift,
                 relaxed=p.coord_relaxed, dp=p.coord_dp, title_trust=p.coord_title_trust,
                 dp_flat=p.coord_dp_flat,
                 **({"circle_ext": True} if p.coord_circle_ext else {}),
                 ref_hint=True,
                 **({"shift_needs_pair": True} if p.coord_shift_needs_pair else {}),
                         **({"pair_no_sub": True} if p.coord_pair_no_sub else {}),
                         **({"pair_only": True} if p.coord_conflict_pair_only else {}),
                         **({"drop_bad": True} if p.coord_conflict_drop_bad else {}),
                         **({"blank_ink": True} if p.coord_blank_ink else {}),
                         consensus_not_same=True,   # 2026-12-22 删开关 coord_consensus_not_same，固化为默认
                         **({"dp_skip_cost": p.coord_dp_skip_cost} if p.coord_dp_skip_cost else {}),
                         **({"line_guard": True} if p.coord_legacy_line_guard else {}))
    alt_match = match.with_alt(cols, alt_id)
    car_main, car_alt = carrier_fn(match, ocr, rare), carrier_fn(alt_match, ocr, rare_alt)
    n_cells = {c.col: len(c.chars) for c in alt_match.columns if c.col in cset}
    if getattr(p, "alt_select", "align") == "admit":
        # 不在这里挑：错格的列先剔掉，其余都当候选，交 seed_admit 两套都准入后定（`products.alt_view`）
        cand = [col for col in cols if _shifted(draft, car_alt, col) < ALT_MAX_SHIFT]
        if cand:
            cs = set(cand)
            ad = AltDraft(
                coord=[r for r in draft.coord if r.col in cs],
                coord_cols=[c for c in draft.coord_cols if c in cs],
                coord_fallback={k: v for k, v in draft.coord_fallback.items() if int(k) in cs},
                coord_conflict_ids=[i for i in draft.coord_conflict_ids if _id_col(i) in cs])
            if alt_id != "a1":
                res.alt_more[alt_id] = AltMore(cand=cand, draft=ad)
            else:
                res.alt_cand = cand
                res.alt_draft = ad
        return
    chosen = []
    for col in cols:
        ca, cm = _covered(draft, col), _covered(res, col)
        a, m = _agree(draft, car_alt, alt_match, col), _agree(res, car_main, match, col)
        eq = sum(1 for c in res.chars if c.col == col and c.align_op == "equal")
        if _shifted(draft, car_alt, col) >= ALT_MAX_SHIFT:
            continue
        if ca >= max(cm, eq) + ALT_MIN_GAIN and ca >= ALT_MIN_FRAC * n_cells.get(col, 0) and a >= m:
            chosen.append(col)
    if not chosen:
        return
    from ..products.alt_view import merge_alt
    merge_alt(res, draft, chosen)


ALT_TEXT_COV = 0.97      # 不分行参照页挑备选候选列：库匹配高分格的 cov 门槛
ALT_TEXT_SLACK = 0.05    # 备选那份高分格占比比主切法低这么多以内才进候选


def _alt_text_ok(main_chars, alt_chars, count_slack: int = -1) -> bool:
    """备选那份这一列的字块像不像字（不分行参照页 `_text_alt_draft` 的候选门槛）：库匹配高分格占比不比主切法低出
    `ALT_TEXT_SLACK`。只筛掉明显不像的；真换不换交 seed_admit 两遍准入定（大字被劈成小注的列，半字常常也是字，
    如「肺」劈成「月」「巿」，库匹配分不出，要看参照文字）。"""
    def hi(chars):
        out = 0
        for ch in chars:
            vs = [v.cov or 0.0 for v in (ch.cand_variants or [])] + [ch.cov or 0.0]
            out += max(vs) >= ALT_TEXT_COV
        return out
    if not main_chars or not alt_chars:
        return False
    ha, hm = hi(alt_chars), hi(main_chars)
    if count_slack >= 0 and ha >= hm - count_slack:
        return True
    return ha / len(alt_chars) >= hm / len(main_chars) - ALT_TEXT_SLACK


def _id_col(rid: str) -> int | None:
    parts = rid.split(":")
    try:
        return int(parts[2])
    except (IndexError, ValueError):
        return None


def attach_coord(res: PageAlignRef, book: str, page: int, match, ocr, rare,
                 cells, corpus: str, neighbors=None, title_formula: str = "",
                 pin_line: int | None = None, relaxed: bool = False, dp: bool = False,
                 title_trust: bool = False, dp_flat: bool = False,
                 shift_needs_pair: bool = False, pair_no_sub: bool = False,
                 pair_only: bool = False, drop_bad: bool = False, blank_ink: bool = False, consensus_not_same: bool = False,
                 circle_ext: bool = False, ref_hint: bool = False, dp_skip_cost: float = 0.0,
                 line_guard: bool = False, pin_row_offset: int = 0, col_shift: bool = True) -> None:
    """在 `res`（现役对位的产物）上补坐标对位：`coord` / `coord_cols` /
    `coord_fallback` / `coord_note`。现役 `chars` 一个字不动。

    `neighbors()`（`coord_neighbor`）→ 迭代 (页差, 邻页 glyph_match, 邻页 rare)：本页定不了位置时借邻页定位。
    `pin_line`（`page_pins`）：这一页钉死的半叶头所在行，直接用，不定位、不借邻页。
    `pin_row_offset`（钉位行的 `row_offset`）：第 c 列对半叶头后第 c−1+offset 行。"""
    from . import align_ref_coord as C
    if cells is None:
        res.coord_note = "没有 Step3 字格产物（cells）"
        return
    lines, starts = C.ref_lines(corpus)
    text = _corpus_text(corpus)
    if not lines or not text:
        res.coord_note = "整理本读不到"
        return
    carrier, cols, carriers = _page_carriers(match, ocr, rare)
    grid = bool(lines) and any(ln.leaf_start for ln in lines[:50])
    if pin_line is not None and grid:
        pm, why = _pin_map(carriers, lines, pin_line, pin_row_offset, over_leaf=col_shift), ""
        res.coord_note = pm.note
    else:
        pm, why = _locate(carriers, lines, starts, text, corpus, grid)
    if pm is None and grid and neighbors is not None:
        pm = _neighbor_map(carriers, lines, starts, text, corpus, neighbors)
        if pm is not None:
            why = ""
            res.coord_note = pm.note
    if pm is None:
        res.coord_note = why
        return
    if grid and pm.base is not None and lines[pm.base].leaf_start and (col_shift or not pin_row_offset):
        shift, nv = C.leaf_col_shift(carriers, lines, pm.base + pin_row_offset)
        if shift and col_shift and nv >= C.COORD_SHIFT_ADOPT_COLS:    # 够多列的字一致：照图挪过来对（人钉的偏移换图后会过期）
            k = pin_row_offset + shift
            pm = _pin_map(carriers, lines, pm.base, k, over_leaf=True)
            res.coord_note = (pm.note + "；" if pin_line is not None else "") + f"整页错一列：{nv} 列的字要对整理本第 c{k:+d} 行，已照此对位" + (
                f"（钉的行偏移 {pin_row_offset:+d} 已过期）" if pin_row_offset else "（疑拆页偏移）")
        elif shift and not pin_row_offset:                 # 整页错一列（多半拆页偏移）：不按错位硬配，整页退回并记专门原因
            pm.col_line.clear()
            pm.col_shift = shift
            res.coord_note = ((res.coord_note + "；") if res.coord_note else "") + (
                f"整页错一列：{nv} 列要对整理本第 c{shift:+d} 行才对得上，疑拆页偏移（有一列不在本页图上）")
    from ..products.kinds.recog import CoordRec
    legacy = {c.id: c for c in res.chars} if res.anchored else {}
    borrowed = _borrowed_legacy(legacy, pm.col_line, lines) if line_guard else []
    for i in borrowed:            # `coord_legacy_line_guard`：跨行借来的现役字不当现役证据
        del legacy[i]
    same = {r.id: r.char for cc in cols for r in cc.chars if r.verdict == "same" and r.char
            and not (consensus_not_same and str(getattr(r, "via", None) or "").startswith("consensus"))}
    work = []
    roster_cols: set[int] = set()
    for cc in cols:
        li = pm.col_line.get(cc.col)
        if li is None:
            res.coord_fallback[str(cc.col)] = (C.COORD_PAST_LEAF if cc.col in pm.past_leaf
                                               else C.COORD_COL_SHIFT if pm.col_shift
                                               else "列行对应不成立")
            continue
        ccells = cells.column(cc.col)
        units = C.column_units(book, page, cc.col, cc, ccells, carrier, symbols=relaxed, circle_ext=circle_ext and relaxed)
        if not units:
            res.coord_fallback[str(cc.col)] = "缺几何（cells 查不到这一列的格）"
            continue
        if relaxed and ccells is not None and "roster" in ccells.flags:
            roster_cols.add(cc.col)          # 职名分支切的列：`coord_relaxed` 可按次序配
        ln = lines[li]
        spans = C.left_solo_spans(getattr(ccells, "flags", None)) if ccells is not None else []
        if spans:        # 左行单行小注段（列旗 jiazhu_left_solo）：整理本对应的夹注压平成逐字的 b 单元再配（没有旗不动）
            ln = C.left_solo_line(ln, C.left_solo_lens(units, spans))
        if circle_ext and relaxed:        # 夹注一行圈号、一行字：整理本该行在圈号位补空位，免得后一格的字落到圈上（汉书 41:10:6）
            ln = C.circle_sub_line(ln, units)
        work.append((cc, units, ln, C.coord_column(units, ln, relaxed=relaxed,
                                                   order_ok=cc.col in roster_cols, gap=blank_ink,
                                                   circle_ext=circle_ext)))
    # 逐列本的格位是绝对值：几何上只有一种配法的列量出页级「格位 → 行号」偏移，
    # 拿它去分有歧义的列（印章假格与字格混在一起时常见）。光盘版没有格位，不做。
    title_re = re.compile(title_formula) if title_formula else None
    bs = sorted(r.b for _cc, _u, _ln, r in work if r.ok and r.unique and r.b is not None)
    if grid and bs:
        b_page = bs[len(bs) // 2]
        work = [(cc, u, ln, r if r.ok else C.coord_column(u, ln, b_hint=b_page, relaxed=relaxed,
                                                          order_ok=cc.col in roster_cols, gap=blank_ink,
                                                          circle_ext=circle_ext))
                for cc, u, ln, r in work]
    dp_cols: list[int] = []
    pair_cols: list[int] = []
    gap_cols: list[int] = []
    cand_top = ({r.id: tuple(c for c, _s in (r.candidates or [])[:C.COORD_DP_TOPK]) for cc_ in cols for r in cc_.chars}
                if dp else {})

    def _take_dp(cc, units, ln, why: str) -> bool:
        """`coord_dp`：几何配法不成立／被冲突闸退回的列改走载体字单调对齐；成了就当坐标对位列收下。"""
        if not dp or not units or "整理本行为空" in why:
            return False
        empty_hit = "空格位上库认出了字" in why
        if empty_hit and not dp_flat:
            return False          # 整理本这一位是空而库认出了字：页与整理本对不上，不拿载体字硬配
        # `coord_dp_flat`：空格位上认出了字的列（字距拉开的题署行，空格位里是印泥）只走逐字字序对齐，那里门槛按字算
        # `coord_circle_ext`：圈号格整理本不录，对齐时先剔掉，配完再给它们记空格位（让 symbol_ref_blank 认）
        syms = [u for u in units if u.sym] if circle_ext else []
        if syms:
            units = [u for u in units if not u.sym]
        d = None if empty_hit else C.coord_dp(units, ln.text_units(),
                                               **({"skip_cost": dp_skip_cost, "topk": cand_top} if dp_skip_cost else {}))
        if d is None and dp_flat:
            d = C.coord_dp_flat(units, ln.text_units(), cand_top)
        if d is None:
            return False
        # 只收有字形证据的格：载体字＝整理本字，或整理本字在这一格库匹配的前 `COORD_DP_TOPK` 名候选里
        # （没有字形证据的格，坐标字只是对齐的推论，不给整理本字，免得下游把它当独立证据放行）
        recs = [r for r in d.recs if r[3] and (carrier(r[0]) == r[3] or r[3] in cand_top.get(r[0], ()))]
        if not recs:
            return False
        if ref_hint:      # `coord_ref_hint`：没有字形证据而被筛掉的整理本字只记提示，不进 coord
            kept = {r[0] for r in recs}
            res.ref_hint.update({r[0]: r[3] for r in d.recs if r[3] and r[0] not in kept})
        res.coord_conflict_ids.extend(_coord_conflict_ids(recs, legacy))
        recs = recs + C.sym_recs(syms)
        res.coord_cols.append(cc.col)
        res.coord.extend(CoordRec(id=i, col=cc.col, slot=sl, sub=sub, ref_char=ch, row=round(g, 2))
                         for i, sl, sub, ch, g in recs)
        dp_cols.append(cc.col)
        return True

    for cc, _units, _ln, r in work:
        if not r.ok:
            if not _take_dp(cc, _units, _ln, r.note):
                res.coord_fallback[str(cc.col)] = r.note
            continue
        is_title = title_re is not None and bool(
            title_re.fullmatch("".join(ch for _i, _sl, _sub, ch, _g in r.recs)))
        blank_hits: list[str] | None = [] if blank_ink else None
        why = _coord_conflict(r.recs, legacy, same, title=is_title, trust=title_trust and is_title,
                              **({"shift_needs_pair": True} if shift_needs_pair else {}),
                              **({"pair_no_sub": True} if pair_no_sub else {}),
                              **({"blank_hits": blank_hits} if blank_ink else {}))
        if why:
            if (pair_only or drop_bad) and why.startswith("与现役对位冲突"):
                kept = _pair_only_recs(r.recs, legacy) if pair_only else None
                if kept is None and drop_bad:
                    kept = _drop_bad_recs(r.recs, legacy)
                    if kept is not None:      # 冲突格的现役字（ngram 配到别列去了）换成坐标字，免得下游拿它当参校字／凭它放行
                        _use_coord_char(res, r.recs, kept)
                if kept is not None:      # `coord_conflict_pair_only`：只退冲突的那一两格，列照用
                    res.coord_conflict_ids.extend(_coord_conflict_ids(r.recs, legacy))
                    res.coord_conflict_ids.extend(blank_hits or [])
                    res.coord_cols.append(cc.col)
                    res.coord.extend(CoordRec(id=i, col=cc.col, slot=sl, sub=sub, ref_char=ch, row=round(g, 2))
                                     for i, sl, sub, ch, g in kept)
                    pair_cols.append(cc.col)
                    continue
            if not _take_dp(cc, _units, _ln, why):
                res.coord_fallback[str(cc.col)] = why
                res.coord_conflict_ids.extend(_coord_conflict_ids(r.recs, legacy))
            continue
        # 孤立弱冲突（见 `_coord_conflict`）：列照用，冲突格仍记进 coord_conflict_ids（seed_admit 不放 match_ref）。
        res.coord_conflict_ids.extend(_coord_conflict_ids(r.recs, legacy))
        if blank_hits:                    # `coord_blank_ink`：空格位上库认出了字，只记这几格，列照用
            res.coord_conflict_ids.extend(blank_hits)
            gap_cols.append(cc.col)
        elif blank_ink and r.note == "空格位夹字":
            gap_cols.append(cc.col)
        res.coord_cols.append(cc.col)
        res.coord.extend(CoordRec(id=i, col=cc.col, slot=sl, sub=sub, ref_char=ch, row=round(g, 2))
                         for i, sl, sub, ch, g in r.recs)
    if borrowed:
        _fix_borrowed(res, borrowed)
    if pair_cols:
        res.coord_note = f"{res.coord_note}；pair 退冲突格 {','.join(map(str, sorted(pair_cols)))}".lstrip("；")
    if dp_cols:
        res.coord_note = f"{res.coord_note}；dp 配列 {','.join(map(str, sorted(dp_cols)))}".lstrip("；")
    if gap_cols:
        res.coord_note = f"{res.coord_note}；空格位有墨列 {','.join(map(str, sorted(gap_cols)))}".lstrip("；")
    if hasattr(res, "col_ref_len"):
        _fill_col_ref_len(res, cols, pm, lines, grid, cells, book, page, carrier,
                          {c: "coord_dp" for c in dp_cols} | {c: "coord_pair" for c in pair_cols},
                          relaxed, circle_ext, getattr(match, "columns", None) or [])


def _fill_col_ref_len(res, cols, pm, lines, grid: bool, cells, book: str, page: int, carrier,
                      src_of: dict, relaxed: bool, circle_ext: bool, all_cols=()) -> None:
    """`PageAlignRef.col_ref_len`：整理本每列的字数，给 GM2 换包拦截（列尾字被削时看出整理本该有几个字）。

    只给走了坐标对位（`res.coord_cols`）的列写整数 n；其余写 n=None 加原因。None 就是不知道，绝不写 0。
    唯一的例外 `src="col_short"`：列因「格数少于整理本字数」退回（列尾被削的典型），整理本行由页级列→行对应定、不靠本列的
    配位，n 照写，让下游看出「这列整理本该有 n 个、格只有这么多」。
    也写 None：本列有圈号格（刻本有、整理本不录，整理本字数会比格数少，n 偏小会让下游误放）、
    左行单行小注段（整理本 a/b 是压平后配的）只给总数 n，n_a/n_b 为 None。"""
    from . import align_ref_coord as C
    from ..products.kinds.recog import ColRefLen
    done = set(res.coord_cols)
    for cc in cols:
        k = str(cc.col)
        li = pm.col_line.get(cc.col)
        why = res.coord_fallback.get(k) or ("列行对应不成立" if li is None else "没走坐标对位")
        short = (cc.col not in done and li is not None and why.startswith(C.COORD_COL_SHORT))
        if (cc.col not in done and not short) or li is None:
            res.col_ref_len[k] = ColRefLen(src=why)
            continue
        ccells = cells.column(cc.col)
        units = C.column_units(book, page, cc.col, cc, ccells, carrier)
        if not units:
            res.col_ref_len[k] = ColRefLen(src="缺几何（cells 查不到这一列的格）")
            continue
        if any(C._is_circle(r, True) or ((ch := carrier(r.id)) and ch in C.CIRCLE_CHARS) for r in cc.chars):   # 没候选的格 carrier 是 None
            res.col_ref_len[k] = ColRefLen(src="本列有圈号格（整理本不录圈号，字数会比格数少）")
            continue
        v = C.ref_line_len(lines[li], grid)
        if C.left_solo_spans(getattr(ccells, "flags", None)):
            v["n_a"] = v["n_b"] = None
        res.col_ref_len[k] = ColRefLen(src="col_short" if short else src_of.get(cc.col, "coord"), line=li, **v)
    _fill_empty_cols(res, cols, pm, lines, grid, all_cols)
    prev = None
    for k in sorted(res.col_ref_len, key=int):
        e = res.col_ref_len[k]
        if e.line is None:
            prev = None
            continue
        if prev is not None and e.line > prev:
            e.skip_before = sum(lines[j].n for j in range(prev + 1, e.line))
        prev = e.line


def _fill_empty_cols(res, cols, pm, lines, grid: bool, all_cols) -> None:
    """一格都没有的列（Step3 整列没认出字／整列漏切，`glyph_match` 里 chars 为空）：整理本那一行有几个字也写进 `col_ref_len`
    （`src="col_empty"`），让下游看出「整理本这一列有 n 个字、页上这一列一格也没有」。

    列→行对应沿用页级对应：逐列本半叶里第 c 列对第 `off+c−1` 行（`off` 是第 1 列的行）；只在页级已对上的各列
    都满足同一个 `off`（至少两列）、且不出本半叶时才认，否则不写（没键＝判不出）。整理本这一行是空列（n=0）写 None
    （src 写明）——None 就是不知道，绝不写 0。"""
    if not grid or pm.base is None or not lines[pm.base].leaf_start or pm.col_shift:
        return
    mapped = {c: li for c, li in pm.col_line.items()}
    offs = {li - (c - 1) for c, li in mapped.items()}
    if len(mapped) < 2 or len(offs) != 1:
        return
    off = next(iter(offs))
    heads = [i for i, ln in enumerate(lines) if ln.leaf_start]
    nxt = next((h for h in heads if h > pm.base), len(lines)) + (off - pm.base)
    have = {c.col for c in cols}
    from ..products.kinds.recog import ColRefLen
    from . import align_ref_coord as C
    for col in all_cols:
        if col.col in have or getattr(col, "chars", None) or is_table_col(col.col):
            continue
        li = off + col.col - 1
        if li < 0 or li >= nxt or li >= len(lines):
            continue
        n = lines[li].n
        if n == 0:
            res.col_ref_len[str(col.col)] = ColRefLen(line=li, src="整理本这一列是空列（n=0）")
            continue
        res.col_ref_len[str(col.col)] = ColRefLen(src="col_empty", line=li, **C.ref_line_len(lines[li], grid))


def _borrowed_legacy(legacy: dict, col_line: dict, lines) -> list[str]:
    """`coord_legacy_line_guard`：列↔行定了的列里，现役 equal 字不在本列整理本行（正文字与夹注两行）里的格 id。"""
    chars: dict[int, set[str]] = {}
    out = []
    for i, lg in legacy.items():
        if lg.align_op != "equal" or not lg.align_char:
            continue
        li = col_line.get(lg.col)
        if li is None:
            continue
        if lg.col not in chars:
            chars[lg.col] = {ch for _p, u in lines[li].text_units() for ch in (u.a, u.b) if ch}
        if lg.align_char not in chars[lg.col]:
            out.append(i)
    return out


def _fix_borrowed(res, borrowed: list[str]) -> None:
    """`coord_legacy_line_guard`：跨行借字的格，坐标对位给了字的改成坐标字（op replace），并在 coord_note 记一笔。"""
    coord = {r.id: r.ref_char for r in res.coord if r.ref_char}
    fixed = 0
    for c in res.chars:
        if c.id in borrowed and c.id in coord and c.align_char != coord[c.id]:
            c.align_char, c.align_op, c.ref_run = coord[c.id], "replace", 1
            fixed += 1
    res.coord_note = f"{res.coord_note}；现役跨行借字 {len(borrowed)} 格（改坐标字 {fixed}）".lstrip("；")


COORD_PAIR_MAX = 2
COORD_PAIR_MIN_AGREE = 3


def _pair_only_recs(recs, legacy: dict):
    """`coord_conflict_pair_only`：整列因「与现役对位冲突」要退回时，看能不能只退冲突格。能 → 返回去掉冲突格的 recs；
    不能（冲突多于 `COORD_PAIR_MAX`、冲突格相邻、冲突格的现役字恰是邻格的坐标字＝整列错位迹象、
    现役与坐标全同的格少于 `COORD_PAIR_MIN_AGREE`）→ None，照旧整列退回。"""
    chs = [r[3] for r in recs]
    bad, agree = [], 0
    for k, (i, _sl, _sub, ch, _g) in enumerate(recs):
        lg = legacy.get(i)
        if lg is None or lg.align_op != "equal":
            continue
        if lg.align_char == ch:
            agree += 1
        elif ch:
            bad.append(k)
        else:
            return None
    if not bad or len(bad) > COORD_PAIR_MAX or agree < COORD_PAIR_MIN_AGREE:
        return None
    if any(b - a == 1 for a, b in zip(bad, bad[1:])):
        return None
    for k in bad:
        lc = legacy[recs[k][0]].align_char
        if any(0 <= j < len(chs) and chs[j] == lc for j in (k - 1, k + 1)):
            return None
    drop = {recs[k][0] for k in bad}
    return [r for r in recs if r[0] not in drop]


COORD_DROP_MIN_AGREE = 3


def _drop_bad_recs(recs, legacy: dict):
    """`coord_conflict_drop_bad`：比 `_pair_only_recs` 宽的只丢冲突格。能 → 去掉冲突格的 recs；不能 → None（照旧整列退回）。
    不能的情形：没有冲突格、冲突格坐标判空、同列全同格少于 `COORD_DROP_MIN_AGREE` 或少于冲突格数、
    冲突格里现役字恰是邻格坐标字的≥2 格且占冲突格一半以上（整列错一位的迹象）。"""
    chs = [r[3] for r in recs]
    bad, agree = [], 0
    for k, (i, _sl, _sub, ch, _g) in enumerate(recs):
        lg = legacy.get(i)
        if lg is None or lg.align_op != "equal":
            continue
        if lg.align_char == ch:
            agree += 1
        elif ch:
            bad.append(k)
        else:
            return None
    if not bad:
        return None
    shifted = sum(1 for k in bad
                  if any(0 <= j < len(chs) and chs[j] == legacy[recs[k][0]].align_char for j in (k - 1, k + 1)))
    if agree == 0 and len(bad) == 1 and shifted == 0:
        pass          # 稀疏列：整列现役 equal 只有这一格（其余没对上），孤立冲突、现役字不是邻格坐标字（vol05 p1 列 4）
    elif agree < COORD_DROP_MIN_AGREE or agree < len(bad):
        return None
    elif shifted >= 2 and shifted * 2 >= len(bad):
        return None
    drop = {recs[k][0] for k in bad}
    return [r for r in recs if r[0] not in drop]


def _use_coord_char(res, recs, kept) -> None:
    """`coord_conflict_drop_bad`：被丢的冲突格，现役记录的字改成坐标字、op 记 replace（原来是 equal）。
    起因（殿本 vol05 1:4:1）：现役 ngram 把这格配成别列的「撰」，坐标字「周」是对的；只丢坐标记录的话，
    待审单的参校字仍取现役「撰」，机器字与它相同就放行了。改成 replace 的坐标字后，现役与库首选不再「互证」，
    参校字显示坐标字。冲突格仍在 coord_conflict_ids（match_ref 不放）。"""
    keep = {r[0] for r in kept}
    want = {r[0]: r[3] for r in recs if r[0] not in keep and r[3]}
    for c in res.chars:
        ch = want.get(c.id)
        if ch is not None and c.align_char != ch:
            c.align_char, c.align_op, c.ref_run = ch, "replace", 1


def _coord_conflict_ids(recs, legacy: dict) -> list[str]:
    """退回列里坐标字与现役 `equal` 字不同的**全部**格（`_coord_conflict` 只报第一格）。

    给 seed_admit 的坐标冲突守卫（match_ref 不放这些格）用：两路对位在这一格打架，match_ref 那句
    「库 × 整理本互证」就不独立了（vol14 cv0.5.9：60:1:5 坐标 拱 / 现役 撰，库 top 以 0.0002
    领先放了 撰）。坐标判空的格不计（库 same 认出字的另有 `空格位上库认出了字` 一条）。"""
    out = []
    for i, _sl, _sub, ch, _g in recs:
        lg = legacy.get(i)
        if ch and lg is not None and lg.align_op == "equal" and lg.align_char != ch:
            out.append(i)
    return out


# 孤立弱冲突不退回整列（2026-10-27，vol15 p50 列 7／9：一格现役 equal 与坐标字不同，其余 6／11 格全同，
# 退回后整列 24 格没字）。整列错一位的特征是多格不合、或不合的现役字恰是邻格的坐标字、或不合处现役 equal 段很长：
# 只有「现役 equal 段 ≤ COORD_WEAK_RUN（单字孤立匹配，最不可靠）、坐标字非空、非邻格错位、整列只此一格、
# 同列至少 COORD_WEAK_MIN_AGREE 格现役 equal 与坐标全同」才算孤立弱冲突，列照用。
COORD_WEAK_RUN = 2
COORD_WEAK_MAX = 1
COORD_WEAK_MIN_AGREE = 5

#: `coord_blank_ink`：「空格位上库认出了字」只记格不退列的护栏——这样的格至多几个，同列有字形证据的字位
#: （库 same 或现役 equal）里与坐标字一致的至少这么多格、且占比不低于 `COORD_BLANK_HIT_MIN_FRAC`。
COORD_BLANK_HIT_MAX = 3
COORD_BLANK_HIT_MIN_AGREE = 5
COORD_BLANK_HIT_MIN_FRAC = 0.8


def _coord_conflict(recs, legacy: dict, same: dict, title: bool = False, trust: bool = False,
                    shift_needs_pair: bool = False, pair_no_sub: bool = False,
                    blank_hits: list | None = None) -> str:
    """坐标对位这一列与别的强证据打架 → 整列退回，返回原因；不打架返回空串。

    vol03 全册实测（未加这道闸时）：坐标对位与现役对位不一致的 83 格落在 15 列上，
    **全部是整列错一位**——光盘版这一行的分行比刻本多/少一个字（行首或行尾的字
    归了邻行），几何上照样配得上（多出来的那格被当成空格位），字却整列错开一格。
    这些格的现役对位几乎全是 `equal`（认出来的字与整理本逐字相同），所以：

    - 与现役 `equal` 位的字不同 → 退回（现役 `replace` 位本身存疑，不作数）；
      例外：孤立弱冲突（`COORD_WEAK_*`，vol15 p50 列 7／9）不退回；
    - 被判成空格位的格，库却以 `same` 认下了一个字 → 退回（锚不上的页没有现役
      对位可比，靠这条挡同一种错位）。

    `title`（本列坐标字整串合卷首题式，`coord_title_formula`）：孤立弱冲突不计数、不看邻格，
    多少格都不退回——题列不会分行错位，现役在印章乱码里零星对上的单字才是错的。强冲突照旧退回。

    `blank_hits`（`coord_blank_ink`，传一个空列表）：空格位上库认出字的格、以及空格位上现役 equal 只是孤立单字
    （`ref_run` ≤ `COORD_WEAK_RUN`）且库不认的格（vol19 p157 列 9：满文字母被认成「之」，difflib 单字对上下半叶的「之上者」）
    不立刻整列退回（现役字恰是邻格坐标字的不算——那是整列错一位，vol93 p18 列 1），先收进这个列表；过了 `COORD_BLANK_HIT_*` 护栏（同列别的字位大多对得上）就只记这几格，过不了照旧退回。"""
    chs = [r[3] for r in recs]
    ids = [r[0] for r in recs]

    def _nb_shift(k: int, j: int, lc: str) -> bool:
        """现役字 `lc` 等于邻格 j 的坐标字：算不算整列错一位的证据。`shift_needs_pair` 关时只看这一条；
        开时还要邻格 j 自己的现役 equal 也错开（与它的坐标字不同）——单边对上的只是孤立认错。"""
        if not (0 <= j < len(chs)) or chs[j] != lc:
            return False
        if not shift_needs_pair:
            return True
        if pair_no_sub and (recs[k][2] or recs[j][2]):   # `coord_pair_no_sub`：夹注半格照原判
            return True
        lj = legacy.get(ids[j])
        return lj is not None and lj.align_op == "equal" and lj.align_char != chs[j]

    agree, weak, strong = 0, [], []
    for k, (i, _sl, _sub, ch, _g) in enumerate(recs):
        lg = legacy.get(i)
        if lg is not None and lg.align_op == "equal":
            if lg.align_char == ch:
                agree += 1
            elif (blank_hits is not None and not ch and lg.ref_run <= COORD_WEAK_RUN and i not in same
                  and lg.align_char not in {chs[j] for j in (k - 1, k + 1) if 0 <= j < len(chs)}):
                blank_hits.append(i)      # 空格位上现役只有孤立单字对上、库也不认：同「空格位上库认出了字」只记格
            elif ch and lg.ref_run <= COORD_WEAK_RUN and title:
                continue
            elif (ch and lg.ref_run <= COORD_WEAK_RUN
                  and not _nb_shift(k, k - 1, lg.align_char)
                  and not _nb_shift(k, k + 1, lg.align_char)):
                weak.append(i)
            else:
                strong.append((i, ch, lg.align_char))
        if ch == "" and i in same:
            if blank_hits is None:
                return f"空格位上库认出了字（{i} 库 same {same[i]}）"
            blank_hits.append(i)
    if blank_hits:
        ev = ok = 0
        for i, _sl, _sub, ch, _g in recs:
            if not ch:
                continue
            lg = legacy.get(i)
            has_eq = lg is not None and lg.align_op == "equal"
            if i in same or has_eq:
                ev += 1
                ok += int(same.get(i) == ch or (has_eq and lg.align_char == ch))
        if (len(blank_hits) > COORD_BLANK_HIT_MAX or ok < COORD_BLANK_HIT_MIN_AGREE
                or ok < COORD_BLANK_HIT_MIN_FRAC * ev):
            i = blank_hits[0]
            del blank_hits[:]
            if i in same:
                return f"空格位上库认出了字（{i} 库 same {same[i]}）"
            return f"与现役对位冲突（{i} 坐标 空 / 现役 {legacy[i].align_char}）"
    if trust:                 # `coord_title_trust`：题列强冲突也不退回（格数＝字数，现役在印章乱码里对错了）
        return ""
    if strong or len(weak) > COORD_WEAK_MAX or (weak and agree < COORD_WEAK_MIN_AGREE):
        i, ch, lc = strong[0] if strong else (weak[0], next(r[3] for r in recs if r[0] == weak[0]), legacy[weak[0]].align_char)
        return f"与现役对位冲突（{i} 坐标 {ch or '空'} / 现役 {lc}）"
    return ""


# ── 补缺本（GUJI-778，2026-11-30 CV0）────────────────────────────────────────────────
# 主参校本（references[0]）在某格是缺字占位（〓／▣／□／私用码）时，到册配置里 `use: fill` 的参校本
# 按上下文找这一位的字：取缺字位两边各至多 FILL_CTX 个主参校本字（别的缺字位当通配），异体归一后
# 先用连续 FILL_ANCHOR 字的锚在补缺本里找候选位，再逐位比上下文，对上 ≥ FILL_MIN_MATCH 字且
# ≥ FILL_MIN_FRAC 才收；几处候选给的字（归一后）不一致就不收。只按坐标对位（`coord`）的页做。
# 结果只写进 `PageAlignRef.ref_fill` 作点校候选，不进放行（准入不读它）。设计：doc/design/多参校本补缺字.md

FILL_CTX = 8
FILL_ANCHOR = 4
FILL_MIN_MATCH = 11
FILL_MIN_FRAC = 0.8
FILL_MAX_HITS = 64      # 一个锚在补缺本里命中太多（套语）就不用它


def fill_refs(book) -> list[tuple[str, str]]:
    """册配置里的补缺本 [(label 或 file, file)]，按 `references[]` 顺序。"""
    out = []
    for r in (getattr(book, "references", None) or [])[1:]:
        if isinstance(r, dict) and r.get("use") == "fill" and r.get("file"):
            out.append((str(r.get("label") or r["file"]), str(r["file"])))
    return out


@lru_cache(maxsize=4)
def _fill_witness_cached(key: tuple) -> tuple:
    from ..report.witness import load_witness
    return tuple(load_witness(f, label, "mid", False, True) for label, f in key)


def fill_witnesses(book) -> list:
    """册配置里 `use: fill` 的补缺本 → 装好的证人（`page_fill: 3` 用；带 8-gram 索引，按文件缓存）。没配 → 空表。"""
    from ..utils.ref_script import reference_path
    key = tuple((label, str(reference_path(f))) for label, f in fill_refs(book))
    return list(_fill_witness_cached(key)) if key else []


def _is_lacuna(ch: str) -> bool:
    """主参校本这位是缺字占位：〓、▣、□（阙字）或私用码（`char_decide_reasons.ref_missing` 再加 □）。"""
    from ..utils.gap import is_ref_missing        # 唯一判据（utils/gap.py）
    return is_ref_missing(ch)


@lru_cache(maxsize=1)
def _fill_vmap():
    from ..clustering.variants import VariantMap
    return VariantMap.load()


@lru_cache(maxsize=4)
def _fill_text(path: str) -> tuple[str, str]:
    """补缺本 → (原字流, 异体归一字流)，两条逐位等长。读不到给 ("", "")。"""
    raw = _corpus_text(path)
    vm = _fill_vmap()
    norm = "".join(s if len(s := vm.semantic(c)) == 1 else c for c in raw)
    return raw, norm


def _anchor(side: list, from_end: bool) -> tuple[str, int] | None:
    """`side` 里离缺字位最近的连续 FILL_ANCHOR 个非通配字 → (锚串, 锚首字到缺字位的距离)。"""
    n = len(side)
    for k in range(n - FILL_ANCHOR, -1, -1) if from_end else range(0, n - FILL_ANCHOR + 1):
        w = side[k:k + FILL_ANCHOR]
        if None not in w:
            return "".join(w), (n - k if from_end else -(k + 1))
    return None


def _find_all(text: str, sub: str) -> list[int]:
    out, i = [], text.find(sub)
    while i >= 0:
        out.append(i)
        if len(out) > FILL_MAX_HITS:
            return []
        i = text.find(sub, i + 1)
    return out


def fill_one(left: list, right: list, raw: str, norm: str) -> tuple[str, int, int] | None:
    """一处缺字位在一份补缺本里找字 → (字, 对上数, 参与数)；找不到或几处说法不一给 None。
    `left`／`right`：缺字位左（前）右（后）的主参校本字（已归一），通配位为 None。"""
    cands = set()
    for side, from_end in ((left, True), (right, False)):
        a = _anchor(side, from_end)
        if a is not None:
            sub, dist = a
            cands.update(q + dist for q in _find_all(norm, sub))
    hits = []
    for q in cands:
        if not (0 <= q < len(norm)):
            continue
        n = m = 0
        for d, t in enumerate(reversed(left), 1):
            if t is not None:
                n += 1
                m += q - d >= 0 and norm[q - d] == t
        for d, t in enumerate(right, 1):
            if t is not None:
                n += 1
                m += q + d < len(norm) and norm[q + d] == t
        if m >= FILL_MIN_MATCH and m >= FILL_MIN_FRAC * n:
            hits.append((m, n, q))
    if not hits or len({norm[q] for _, _, q in hits}) > 1:
        return None
    m, n, q = max(hits)
    return raw[q], m, n


def attach_ref_fill(ar: PageAlignRef, fills: list[tuple[str, str, str]]) -> None:
    """按坐标对位的整理本字（`ar.coord`，阅读顺序）找缺字位，逐份补缺本（`[(src, raw, norm)]`）找字，写 `ar.ref_fill`。"""
    if not fills:
        return
    seq = []
    for col in sorted({c.col for c in ar.coord}):
        seq += sort_by_reading([c for c in ar.coord if c.col == col])
    seq = [c for c in seq if c.ref_char]
    vm = _fill_vmap()
    toks = [None if _is_lacuna(c.ref_char) else vm.semantic(c.ref_char) for c in seq]
    for i, c in enumerate(seq):
        if toks[i] is not None:
            continue
        left, right = toks[max(0, i - FILL_CTX):i], toks[i + 1:i + 1 + FILL_CTX]
        for src, raw, norm in fills:
            r = fill_one(left, right, raw, norm)
            if r is not None:
                ar.ref_fill[c.id] = RefFillRec(char=r[0], src=src, match=r[1], ctx=r[2])
                break
