"""Step6 上下文裁决：库候选 + OCR 候选 + 同列前文 → 定字。

**2026-10-18（sheldon 定）：Step5-c `ocr_candidates` 已删**，本步不再声明它为可选上游，
OCR 这一路恒缺席（`omap` 恒空，等价于此前书级开关关着的行为）。下文提到 OCR 的地方是历史说明。

包的是 `clustering/context_step`（策略注册表）+ `recognize_flow.fuse_priors`
（两路候选融合）+ `seeding.build_seed_lm`（本书 3-gram 0.9 + 通用 0.1 线性
插值）。**算法一行没改。**

## 两条铁律（换任何模型都不许破，抄自 context_step 模块头）

1. **字形层不可改写**：只在候选集合内重排，不得引入候选外的字。参考文本与
   语料多为正字化文本，放开这条就会把本版的异体用字「改正」掉，破坏字形库
   的真实性。
2. **门槛化，不做全局重排**：`context-correction` 集 1681 真实槽位实测，对
   含库匹配证据的强先验做**无条件重排在任何 λ 下净亏**（λ=0.95 仍救 17/坏 34）；
   语义 margin 过阈才动手（生产阈 0.70：303 条实审全对）。拿不准就保持基线。

## 为什么产物要带语料指纹

LM 是从语料训的，语料换了同一批候选的裁决就会变，而代码/参数/上游产物一个
都没动——同 `glyph_match` 带库指纹是一回事（那一步的模块头有完整论证）。
`corpus_fingerprint` 因此进参数、参与 `params_hash`。

## 上下文取法

同列**前文**：按**阅读顺序**（`utils/jiazhu_order.sort_by_reading`，与
`row_boundaries.reading_order` 同源）取本列已定字位里最近的若干个。没有夹注
的列，读序就是 slot 升序；有夹注时一段内先读 a 子列全部、再读 b 子列全部，
**不能按 (slot, sub) 排**——那样两行小字会交错成「兩採淮進鹽本政」，前向
n-gram 必然给不出 margin（2026-09-06 实测与修复）。
LM 是前向 n-gram，只看前文。跨列不接（`reading_order` 的输入就是一列），
列首字位因此没有上下文，退化成纯先验融合——`ContextResult.decision.
used_context` 会注明。

## 【2026-09-10】线上外部大模型：只调候选顺序，不自动放行

承接 `Step6-上下文裁决/方案-外部LLM.md`（离线评测已证明 `oracle_llm`
策略接答案表能把 `top1_gain` 从 +1.31% 提到 +3.99%）。本节把外部大模型
从「离线答案表」升级成「处理每册时线上真问」，用户 2026-09-10 定的政策
（`overview` 会话记录）：

1. **只在 `gated_ngram` 过不了 `margin_gate` 时才问**——省成本，且
   ngram 已经稳赢的位问了也白问（评测集选题同一条纪律）；
2. **答案只用来调候选顺序（`ranked` 重排 + `llm_suggestion` 字段），
   不自动放行**：`char` 仍然只在 `context` 门槛过了才设，`source` 语义
   不变。是否要开自动放行是**下一步的决定，不是本次的默认行为**——
   本次刻意不做，等 `llm_online_calls` 日志攒够真实调用量、跟人审结果
   对上算出线上正确率再说；
3. **默认关闭**（`enable_online_llm=False`）：这是要花钱的线上调用，
   不能因为跑一次 `context_decide` 就默默产生 API 账单，必须显式开。

线上调用复用 `clustering/llm_context.py` 的 `LLMContextJudge`/
`prompt_with_candidates`/`parse_answer`，**不重新发明**。每次调用（无论
候选内命中与否）都追加写一行到 `output/llm_online_calls/<book>.jsonl`，
字段口径与离线评测报告的 `rows` 一致，供 `scripts/measure_llm_online_
accuracy.py` 后续跟人审的反馈事件（`feedback/events.py`，按 cell id 关联）
拼出「线上真实正确率」。

`context_after` 与离线评测的**教师强制**（拼接金标）不同——生产时还不
知道后文的真实字，只能用本列剩余字位的**原始候选 top1**（未经裁决）拼，
是弱于评测集的近似，已在日志与函数文档里注明，避免拿线上正确率数字
直接跟离线 27~47% 比。

## 【2026-09-28】5-b 生僻字候选并入候选池（D 道，overview#126），缺省关

`rare_topk > 0` 时 `rare_candidates` 前 k 名按名次 1/r 归一、乘 `rare_weight`
并进 `fuse_priors`（`extra`）。只扩池、只改先验：`same` 档继承、门槛化、只在候选
集合内选这三条都没动。5-b 与库首位一致 → 先验更尖、margin 更高；不一致 → margin
被摊薄、更多落人审——后者正是它挡住错放的方式。

实测（沙箱，k=5；`research/rare_downstream/`）：

| rare_weight | vol03 待审率 | vol03 放出格与光盘版字面不同（sub.*） |
|---|---|---|
| 关 | 3.72% | 130 |
| 0.5 | 4.09% | 122 |
| **1.5（缺省，同 OCR 权重）** | 4.28% | **93** |
| 3.0 | 4.44% | 92 |

全唐文 v006（`seed_admit.use_context` 开时）人裁难例上 context 通道错放 60 → 4 格
（含异体口径），待审率 26.8% → 24.4%。
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..core.workspace import corpus_path
from ..products.alt_id import carry_alt_id
from ..products.kinds.recog import (AiEvidence, ColumnDecision, DecisionRec,
                                    GroupRec, PageDecision, PageMatch)
from ..utils.jiazhu_order import sort_by_reading
from .decide import OPEN_SET_GUARD, agree_unsure, open_set_claims, open_set_ref_chars

# ⚠️ 走 core.workspace.corpus_path，不要写死相对路径——见 align_ref.py 模块头
# 「2026-09-11」一节，硬编码相对路径曾导致读到仓内过期样本而非工作区真语料。
DEFAULT_CORPUS = str(corpus_path("zongmu_wenyuange_wikisource.txt"))
DEFAULT_LLM_LOG_DIR = "output/llm_online_calls"


def _log_llm_call(log_dir: str, book: str, row: dict) -> None:
    """追加一行到 `<log_dir>/<book>.jsonl`。只追加，不覆盖——同一本书
    多次跑会累积多条同 id 记录，测正确率时按 (id, ts) 去重/取最新即可，
    这里不做去重（去重是读侧的事，写侧只管别丢）。"""
    p = Path(log_dir) / f"{book}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def ai_evidence_fingerprint(path: str) -> str:
    """词典+AI 证据文件的内容指纹（sha256 前 16 位）；文件不在记 `missing`——
    配了路径却没文件是配置错，`load_ai_evidence` 会报错，这里只管让指纹可算。"""
    from ..products.store import sha256_file
    p = Path(path)
    return sha256_file(p)[:16] if p.exists() else "missing"


_AI_CACHE: dict[str, dict[str, tuple[list[GroupRec], AiEvidence | None]]] = {}


def load_ai_evidence(path: str, fingerprint: str) -> dict[str, tuple[list[GroupRec], AiEvidence | None]]:
    """读逐格 JSONL → {字位 id: (groups, ai)}，按内容指纹缓存（一次 run 几十页共用）。
    每行按 `GroupRec` / `AiEvidence` 校验；行里别的键（如核对用的 `img`）忽略。
    配了路径却读不到直接报错，不静默退化成「没有 AI」（子会话须知铁律）。"""
    hit = _AI_CACHE.get(fingerprint)
    if hit is not None:
        return hit
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"context_decide.ai_evidence 指向的文件不存在: {p}")
    out: dict[str, tuple[list[GroupRec], AiEvidence | None]] = {}
    with open(p, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            if "key" not in d:
                raise ValueError(f"{p}:{n} 缺 key")
            groups = [GroupRec.model_validate(g) for g in d.get("groups") or []]
            ai = AiEvidence.model_validate(d["ai"]) if d.get("ai") else None
            out[str(d["key"])] = (groups, ai)
    _AI_CACHE[fingerprint] = out
    return out


_CORPUS_FP_CACHE: dict[tuple[str, int, int], str] = {}


def corpus_fingerprint(paths: list[str]) -> str:
    """语料指纹：每份 (name, 内容 sha256) 的哈希。见模块头。

    2026-09-27 起按内容算（此前是 mtime_ns:size）：mtime 随各机器 checkout 而变，
    云端算好的 Step6 产物运到服务器会无故判过期。同一进程内按 (路径, mtime, size) 缓存。"""
    from ..products.store import sha256_file
    parts = []
    for s in paths:
        p = Path(s)
        if p.exists():
            st = p.stat()
            key = (str(p), st.st_mtime_ns, st.st_size)
            h = _CORPUS_FP_CACHE.get(key)
            if h is None:
                h = sha256_file(p)[:16]
                _CORPUS_FP_CACHE[key] = h
            parts.append(f"{p.name}:{h}")
        else:
            parts.append(f"{p.name}:missing")
    if not parts:
        return "nocorpus"
    return hashlib.sha256("|".join(sorted(parts)).encode()).hexdigest()[:16]


#: 上下文至少几个已定字才算「有上下文」（同列前文）。空＝0 个。
MIN_CONTEXT = 1
#: 产物里 `abstain` 的取值：上下文为空 → 不凭先验冒充上下文放行。
ABSTAIN_EMPTY_CONTEXT = "ctx_empty"


def empty_context_abstain(res, context, strategy: str = "gated_ngram") -> str | None:
    """这一格的「上下文」判字是否该弃权：`gated_ngram` 策略下前文不足 `MIN_CONTEXT` 个字、
    或决策没用上上下文（`used_context` 假）＝margin 只是先验，返回 `ctx_empty`；否则 None。
    答案表策略（`oracle_llm`）与基线 `prior` 不走这条（它们本来就不靠 n-gram 上下文）。"""
    if strategy != "gated_ngram":
        return None
    if len(context or ()) < MIN_CONTEXT or not getattr(getattr(res, "decision", None), "used_context", False):
        return ABSTAIN_EMPTY_CONTEXT
    return None


class ContextDecideParams(BaseModel):
    #: 整理本语料文件路径；路径不进指纹，内容由 `corpus_fingerprint` 把关。
    corpus: str = DEFAULT_CORPUS
    #: 泛古籍语料目录（相对路径锚在仓根），文意判断的补充语料；路径不进指纹。
    general_corpus_dir: str = "corpus/external"
    corpus_fingerprint: str = ""
    """语料指纹，留空自动填——理由同 `glyph_match` 的库指纹。"""
    strategy: str = "gated_ngram"     # context_step.STRATEGIES 里的名字
    margin_gate: float = 0.70         # 门槛化的阈；生产值，303 条实审全对
    variants: str = ""                # 异体表路径；空 = VariantMap 默认
    context_window: int = 6           # 同列前文取几个字
    max_ranked: int = 5               # 往产物里存几个候选

    # ── 线上外部大模型（见模块头【2026-09-10】），默认关闭 ──────────────
    enable_online_llm: bool = False   # 要花钱的线上调用，必须显式开
    """【不缺省开·适用范围（12-21 开关扫描，CV4）】在线调大模型 API，项目规矩「不在线调 API」，只读裁定缓存"""
    llm_provider: str = "qwen"        # qwen | glm；qwen-plus 离线评测最优
    llm_model: str = ""               # 空 = provider 默认档（见 llm_context.ENDPOINTS）
    llm_context_chars: int = 10       # 上/下文各取多少字，同评测集口径
    #: 大模型在线调用的日志与缓存目录；只记调用，不影响产物，不进指纹。
    llm_log_dir: str = DEFAULT_LLM_LOG_DIR

    # ── 词典+AI 证据（异步外包段导回，2026-09-27 D-Step6）──────────────────
    # 方案：overview 进度/Step6-上下文裁决/方案-词典加AI接入管线.md §三、§七。
    # 逐格 JSONL（`{key, groups, ai}`），run_page 把 groups/ai 挂到对应 DecisionRec 上。
    # **只进产物、不改放行**：char/margin/source/ranked 一概不动，seed_admit 不读 ai。
    # 路径缺省由书级配置 `step6_ai:` 填（`core.step._with_book_step6_ai`）。
    #: 词典＋AI 证据 JSONL 路径（异步外包段导回）；只进产物、不改放行，空＝不挂；路径不进指纹，内容由 `ai_evidence_fingerprint` 把关。
    ai_evidence: str = ""
    ai_evidence_fingerprint: str = ""
    """证据文件内容哈希，留空自动填——换了文件，产物要判过期。"""

    # ── 5-b 生僻字候选并入候选集（2026-09-28，D 道 overview#126），缺省关 ─────
    rare_topk: int = 0
    """取 `rare_candidates` 前几名并进先验候选池。**0 = 关（缺省）**：不读 5-b、不进
    指纹、不进参数哈希。书 yaml `params: {context_decide: {rare_topk: 5}}` 打开。
    只**扩候选集**、按名次给先验（`rare_priors`），`same` 档继承、门槛化、字形层
    不可改写这三条铁律都不动——5-b 的字进了候选池，才轮得到 LM 在它们之间选。"""
    read_3c: bool = False
    """`rare_topk > 0` 时「按图前几名」改读 3c `glyph_candidate` 而不是 5-b（A7，2026-11-28）。缺省关、关时不进 dump，产物逐字节同。
    【不缺省开·适用范围（12-21 开关扫描，CV4）】改读 3c 候选（余弦）而非 5-b：3c 余弦跨书差 0.03，阈值要按书重标（CV3 11-28）；是读口迁移不是修复，等 3c 全书落地与 QTW lead_5b 重标"""
    rare_weight: float = 1.5
    """5-b 这一路在 `fuse_priors` 里的总权重（按名次 1/r 归一后乘它）。缺省与 OCR
    一路同权（`OCR_WEIGHT`=1.5，库一路是 3.0×cov）：只扩池、不喧宾夺主。只在
    `rare_topk > 0` 时进参数哈希。"""

    alt_columns: bool = True
    """row_segment 备选切法的列（`glyph_match.alt_columns`）也做上下文裁决，记进产物 `alt_columns`（2026-11-20 脉经，GUJI-774；
    缺省关、关时不进参数 dump，产物逐字节不变）。原先备选列只有库匹配、没有本步（`products/alt_view.DROP_KINDS`），
    seed_admit 按列比两遍准入时备选那遍少了 context 通道，没有参照文字的页（脉经序页）备选格线明明切对了也比不过主切法
    （01 7:7 备选 20 字全认对、待审 10，主切法切错、待审 8）。备选列的格 id 与主切法同号，所以 5-b 生僻字候选与词典+AI 证据
    （按 id 取）不并进备选列。"""

    agree_as_unsure: bool = True
    """3a 一致度升档的 same（`via="agree:<一致度>"`）按升档前的 unsure 裁决，不当 db_same 继承（2026-12-01，CV4；缺省开，影子期不放行）。
    与 seed_admit `agree_as_unsure` 同步开关；缺省值 true 不进参数 dump，写 false 才进。"""

    open_set_ref: bool = True
    """guard=open_set 的格（3a 库外字拒识降档）给邻格当上下文时用整理本字、没有当未知（CV4 12-01，CV0 定）；缺省关、关时不进参数 dump，
    关着时这类格对邻格一律当未知（不用 3a 原字）。开了才读 align_ref（`optional_consumes_when`），align_ref 改了会判本步过期。
    CV3 为某本书开 `glyph_match.open_set.enforce` 时，这本书的 context_decide 同时开它。"""

    @property
    def open_set_ref_on(self) -> bool:
        """给 `optional_consumes_when` 用：读 align_ref 整理本字当 open_set 格的邻格上下文。"""
        return self.open_set_ref

    @property
    def rare_5b_on(self) -> bool:
        """给 `optional_consumes_when` 用：读 5-b 的开关（`rare_topk` 开且没改读 3c）。"""
        return bool(self.rare_topk) and not self.read_3c

    @property
    def cand_3c_on(self) -> bool:
        """给 `optional_consumes_when` 用：读 3c 的开关。"""
        return bool(self.rare_topk) and self.read_3c

    @model_serializer(mode="wrap")
    def _drop_empty_ai(self, handler):
        """两个 ai_* 字段为空时不进 dump：没接 AI 的书 `params_hash` 与加字段前逐位
        相同，四庫等已跑的 context_decide 产物不会因为这次改代码全体判过期。
        `rare_*` 同理：`rare_topk == 0` 时两个字段都不进 dump。"""
        d = handler(self)
        if isinstance(d, dict) and not self.ai_evidence:
            d.pop("ai_evidence", None)
            d.pop("ai_evidence_fingerprint", None)
        if isinstance(d, dict) and self.agree_as_unsure:
            d.pop("agree_as_unsure", None)
        if isinstance(d, dict) and self.alt_columns:      # 缺省开（12-21）：缺省不进 dump，关写 alt_columns: false
            d.pop("alt_columns", None)
        if isinstance(d, dict) and not self.rare_topk:
            d.pop("rare_topk", None)
            d.pop("rare_weight", None)
        if isinstance(d, dict) and not self.read_3c:
            d.pop("read_3c", None)
        if isinstance(d, dict) and self.open_set_ref:      # 缺省开（12-21）：缺省不进 dump，关写 open_set_ref: false
            d.pop("open_set_ref", None)
        return d

    def _corpus_paths(self) -> list[str]:
        """本册整理本 + 泛古籍语料。**相对路径锚在仓根，不靠进程 cwd**（2026-09-21 修）。

        `general_corpus_dir` 缺省是相对路径 `corpus/external`，原先直接
        `Path(...)` 解析——于是同一份参数在不同 cwd 下得出不同的语料清单、
        不同的 `corpus_fingerprint`：在 cv 仓根下跑扫得到两份泛语料，在工作区下跑
        一份都扫不到。跑管线（cwd=工作区）与查 `status`（cwd=cv 仓）因此永远对不上，
        `context_decide` **跑完立刻又判过期，循环无解**（bxgb 实测）。

        这两份泛语料是**引擎自带、跨书共用**的（不是某本书的资料），所以锚仓根是对的；
        与 `core.workspace.corpus_path` 第 80 行那条警告同源——那次修了 `DEFAULT_CORPUS`，
        漏了这里。绝对路径原样用。
        """
        out = [self.corpus]
        d = Path(self.general_corpus_dir)
        if not d.is_absolute():
            from ..core.workspace import REPO_ROOT
            d = REPO_ROOT / d
        if d.is_dir():
            out += [str(p) for p in sorted(d.glob("*.txt"))]
        return out

    def model_post_init(self, _ctx) -> None:
        if not self.corpus_fingerprint:
            object.__setattr__(self, "corpus_fingerprint",
                               corpus_fingerprint(self._corpus_paths()))
        if self.ai_evidence and not self.ai_evidence_fingerprint:
            object.__setattr__(self, "ai_evidence_fingerprint",
                               ai_evidence_fingerprint(self.ai_evidence))

def rare_priors(chars: list[str]) -> list[tuple[str, float]]:
    """5-b 前 k 名 → `fuse_priors(extra=…)` 要的 `[(字, 强度)]`：按名次 1/r 归一到和为 1。
    不用 5-b 的 `score`——各来源量纲不同、不可比（见 `align_ref.rare_topk_map`）。"""
    w = [1.0 / (i + 1) for i in range(len(chars))]
    z = sum(w) or 1.0
    return [(c, x / z) for c, x in zip(chars, w)]


@register_step
class ContextDecideStep(Step):
    spec = StepSpec(
        id="context_decide", title="4b 上下文裁决", version="1.0", unit="cell",
        consumes=("glyph_match",), optional_consumes=("rare_candidates", "glyph_candidate", "align_ref"),
        optional_consumes_when=(("rare_candidates", "rare_5b_on"), ("glyph_candidate", "cand_3c_on"), ("align_ref", "open_set_ref_on")),
        produces=("context_decision",),
        params=ContextDecideParams,
        needs=("corpus",),
        code_deps=("open_guji_cv.clustering.context_step",
                   "open_guji_cv.clustering.recognize_flow",
                   "open_guji_cv.clustering.lm",
                   "open_guji_cv.utils.jiazhu_order",
                   # 2026-12-01 补登记（#2345 agree_as_unsure 起 import agree_unsure）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.steps.decide"),
        # 路径不进指纹（2026-09-29 K238）：`corpus` 缺省是仓内绝对路径（换机器就变），
        # 内容由 `corpus_fingerprint` 把关（只认文件名 + 内容哈希）；`ai_evidence` 同理
        # 有 `ai_evidence_fingerprint`；`llm_log_dir` 只是调用日志落哪，不影响产物。
        # `variants` 没有内容指纹，故意不在此列。
        path_params=("corpus", "general_corpus_dir", "ai_evidence", "llm_log_dir"),
    )

    def _decider(self, p: ContextDecideParams):
        """策略 + LM。按 (策略, 语料指纹) 缓存——一次 run 里几十页共用，
        每页重训 LM 要几十秒。"""
        key = (p.strategy, p.corpus_fingerprint, p.margin_gate, p.variants)
        cached = getattr(self, "_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        from ..clustering.context_step import build_strategy
        from ..clustering.seeding import build_seed_lm
        from ..clustering.variants import VariantMap
        paths = p._corpus_paths()
        book_text = Path(paths[0]).read_text(encoding="utf-8") if Path(paths[0]).exists() else ""
        lm = build_seed_lm(book_text, general_corpus=paths[1:])
        # `semantic_fn` 是**语义归一**（异体归到同一语义），生产同源：
        # semantic_margin 靠它让「珎/珍」这类同语义异体不摊薄 margin，
        # 而字形层仍取图上的精确异体（charset_and_lm.md §四）。
        vmap = VariantMap.load(p.variants or None)
        decider = build_strategy(p.strategy, lm=lm, semantic_fn=vmap.semantic)
        self._cache = (key, decider)      # type: ignore[attr-defined]
        return decider

    def _llm_judge(self, p: ContextDecideParams):
        """`LLMContextJudge` 按 (provider, model) 缓存，同一次 run 共用一个
        实例（连带它的磁盘缓存/限流状态）。`enable_online_llm=False` 时
        不会被调用到——调用方（`run_page`）先判开关，这里只管构造。"""
        key = (p.llm_provider, p.llm_model)
        cached = getattr(self, "_llm_judge_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        from ..clustering.llm_context import LLMContextJudge
        judge = LLMContextJudge(p.llm_provider, model=p.llm_model or None,
                                cache_path=Path(p.llm_log_dir) / "_cache"
                                / f"{p.llm_provider}_{p.llm_model or 'default'}.json",
                                rate_limit_s=0.3)
        self._llm_judge_cache = (key, judge)   # type: ignore[attr-defined]
        return judge

    @staticmethod
    def _raw_top1(rec, omap: dict, fuse) -> str:
        """某字位（还没轮到裁决）的原始候选 top1——供 context_after 用。
        **不是**金标、**不是**已裁决字，只是当前证据下最可能的猜测，比离线
        评测的教师强制（拼接真实后文）弱，见模块头【2026-09-10】说明。"""
        o = omap.get(rec.id)
        priors = fuse(list(rec.candidates), list(o.topk) if o else [], s2t=False)
        if not priors:
            return ""
        return max(priors.items(), key=lambda kv: kv[1])[0]

    def _ask_llm_online(self, ctx: RunContext, p: ContextDecideParams, page: int,
                        r, priors: dict[str, float], ordered: list, i: int,
                        omap: dict, decided: list[tuple[int, str]]) -> str | None:
        """问一次外部大模型，记日志，返回解析出的字（不在候选内/解析失败
        则返回 None）。只在 `run_page` 里 margin 未过门槛时才被调用。"""
        from ..clustering.llm_context import prompt_with_candidates
        from ..clustering.recognize_flow import fuse_priors

        before = "".join(c for _s, c in decided[-p.llm_context_chars:])
        after_chars: list[str] = []
        for j in range(i + 1, len(ordered)):
            if len(after_chars) >= p.llm_context_chars:
                break
            ch = self._raw_top1(ordered[j], omap, fuse_priors)
            if ch:
                after_chars.append(ch)
        item = {"context_before": before[-p.llm_context_chars:],
               "context_after": "".join(after_chars),
               "candidates_chars": sorted(priors, key=lambda c: -priors[c])}
        prompt = prompt_with_candidates(item, ctx.book.title)

        try:
            judge = self._llm_judge(p)
        except Exception as e:      # NoAPIKeyError 等——显式开了在线调用却没
                                     # key，是配置错误，直接报错退出，不静默跳过
                                     # （子会话须知铁律：不许悄悄退化成纯 ngram）
            raise RuntimeError(
                f"enable_online_llm=True 但构造 {p.llm_provider} 调用层失败: {e}"
            ) from e

        t0 = time.time()
        answer = judge.ask(r.id, prompt)
        _log_llm_call(p.llm_log_dir, ctx.book.id, {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "id": r.id, "book": ctx.book.id, "page": page,
            "candidates_chars": item["candidates_chars"],
            "context_before": item["context_before"],
            "context_after": item["context_after"],
            "provider": answer.provider, "model": answer.model,
            "llm_raw_text": answer.raw_text, "llm_parsed_char": answer.parsed_char,
            "llm_parse_ok": answer.parse_ok,
            "llm_answer_in_candidates": bool(answer.parsed_char
                                             and answer.parsed_char in priors),
            "cached": answer.cached, "latency_s": round(answer.latency_s, 3),
            "prompt_tokens": answer.prompt_tokens,
            "completion_tokens": answer.completion_tokens,
            "error": answer.error,
            "wall_time_s": round(time.time() - t0, 3),
        })
        if answer.parse_ok and answer.parsed_char in priors:
            return answer.parsed_char
        return None

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        from ..clustering.recognize_flow import fuse_priors
        from .align_ref import _with_book_corpus
        p: ContextDecideParams = ctx.params_for(self)  # type: ignore[assignment]
        # 没显式指定就用这册书自己的整理本——理由与踩过的坑见 `_with_book_corpus`。
        # 本步尤其要紧：语料错了 n-gram 会退化成「只有两份泛古籍语料」，
        # 「人」比「入」常见，于是每个「入」都判成「人」（见 `book_corpus` docstring）。
        p = _with_book_corpus(p, ctx)
        match: PageMatch = ctx.product("glyph_match", page)
        if p.agree_as_unsure:
            match = agree_unsure(match)
        decider = self._decider(p)
        ai_map = (load_ai_evidence(p.ai_evidence, p.ai_evidence_fingerprint)
                  if p.ai_evidence else {})

        omap: dict = {}                    # Step5-c 已删（2026-10-18）：OCR 这一路恒缺席
        rmap: dict[str, list[str]] = {}
        if p.rare_topk:
            from .align_ref import topk_src_map
            rmap = topk_src_map(ctx, page, p.rare_topk, p.read_3c)
        # guard=open_set 的格（3a 库外拒识降档）：3a 字不可信，当邻格上下文时有整理本字用整理本字、没有当未知，
        # 不用 3a 原字（`open_set.claim` 只作诊断）。没有 open_set 格时 `os_ref` 恒空、行为不变。`open_set_ref` 开着才读 align_ref（进 consumes）
        os_ref: dict[str, str] = (open_set_ref_chars(ctx, page) if p.open_set_ref and open_set_claims(match) else {})

        def _decide_column(cc, rmap, ai_map) -> ColumnDecision:
            if not cc.ok:
                return ColumnDecision(col=cc.col, ok=False, error=cc.error)
            recs: list[DecisionRec] = []
            decided: list[tuple[int, str]] = []      # (slot, 定字)，同列前文
            # ⚠️ **按阅读顺序**，不是 (slot, sub)（2026-09-06 修）。夹注一段里
            # a/b 两个子列各是一行小字，(slot, sub) 排出来是交错的：
            #     兩(17a) 採(17b) 淮(18a) 進(18b) 鹽(19a) 本(19b) 政(20a)
            # 前向 n-gram 看到「兩採淮進鹽本政」当然给不出 margin——实测 22 条
            # 夹注人审里 13 条库 top == OCR top、本该 dual 放行，全被「上下文
            # margin 不足」拦下。正确读序是 兩淮鹽政 採進本（先 a 全部再 b 全部）。
            # 规则与 row_boundaries.reading_order 同源，见 utils/jiazhu_order。
            ordered = sort_by_reading(cc.chars)
            for i, r in enumerate(ordered):
                # same 档直接继承——库匹配的 precision 是 1.0000 硬约束，
                # 让 LM 去重排它只会净亏（context_step 铁律 2）。
                # 5a 共识升档的 same（via="consensus:<n>"）按升档前的 unsure 裁决，不当 db_same 继承（2026-12-22 删开关 consensus_as_unsure，固化为默认；A23 第 7 轮、CV0 12-05 缺省开）
                if r.verdict == "same" and r.char and not str(getattr(r, "via", None) or "").startswith("consensus"):
                    recs.append(DecisionRec(id=r.id, slot=r.slot, sub=r.sub,
                                            char=r.char, margin=1.0, source="db_same",
                                            ranked=[(r.char, 1.0)]))
                    decided.append((r.slot, r.char))
                    continue
                o = omap.get(r.id)
                rc = rmap.get(r.id)
                priors = fuse_priors(list(r.candidates),
                                     list(o.topk) if o else [],
                                     s2t=False,      # OCR 那边已经扩过 s2t
                                     **({"extra": rare_priors(rc), "w_extra": p.rare_weight}
                                        if rc else {}))
                if not priors:
                    recs.append(DecisionRec(id=r.id, slot=r.slot, sub=r.sub,
                                            source="none"))
                    if r.id in os_ref and getattr(r, "guard", None) == OPEN_SET_GUARD:
                        decided.append((r.slot, os_ref[r.id]))
                    continue
                context = tuple(c for _s, c in decided[-p.context_window:])
                res = decider.decide(priors, context=context)
                # **门槛化**：margin 不过阈就弃权，落回人审（铁律 2）
                ok = res.margin >= p.margin_gate
                # 上下文为空（列首、前文都没定下来）或策略没用上上下文：margin 只来自先验，不是上下文证据，
                # 不许挂 source=context 去放行——弃权并留标记（2026-12-22，GM3 报空上下文照样放行；对所有书生效）
                abstain = empty_context_abstain(res, context, p.strategy)
                # 前文链保持原样：弃权只管本格不当 context 放行，仍按原先 ok 进「同列前文」。
                # （86190d57 初版连前文链一起断掉：后面的格丢了真上下文，hard_pair 护栏失效，
                # 史記16 回放出 16:90:1:17 曰→日 审→放；2026-12-22 修）
                chain_ok = ok
                if abstain:
                    ok = False
                ranked = [(c, round(float(v), 4))
                         for c, v in getattr(res.decision, "ranked", [])[:p.max_ranked]]
                llm_suggestion = None
                # 线上外部大模型：只在过不了门槛时问，只调 ranked 顺序，
                # 不碰 char/source（模块头【2026-09-10】，默认关闭）
                if not ok and p.enable_online_llm and len(priors) >= 2:
                    llm_suggestion = self._ask_llm_online(
                        ctx, p, page, r, priors, ordered, i, omap, decided)
                    if llm_suggestion and llm_suggestion in priors:
                        # LLM 建议的字可能排在原始 ranked 截断线之外（比如
                        # 候选第 6 名），重排后要再截一次，不然 ranked 会
                        # 悄悄超过 max_ranked
                        ranked = ([(llm_suggestion, priors[llm_suggestion])]
                                 + [(c, v) for c, v in ranked
                                    if c != llm_suggestion])[:p.max_ranked]
                recs.append(DecisionRec(
                    id=r.id, slot=r.slot, sub=r.sub,
                    char=res.surface if ok else None,
                    margin=round(float(res.margin), 4),
                    source="context" if ok else "prior",
                    **({"abstain": abstain} if abstain else {}),
                    used_context=bool(getattr(res.decision, "used_context", False)),
                    ranked=ranked,
                    llm_suggestion=llm_suggestion if llm_suggestion in priors else None))
                if getattr(r, "guard", None) == OPEN_SET_GUARD:
                    # open_set 格给邻格当上下文：只认整理本字，自己的上下文判法结果（弱证据链）也不算稳定字
                    if r.id in os_ref:
                        decided.append((r.slot, os_ref[r.id]))
                elif chain_ok and res.surface:
                    decided.append((r.slot, res.surface))
            if ai_map:
                # 词典+AI 证据只挂上去，不动 char/margin/source/ranked（只进产物、不改放行）
                for rec in recs:
                    ev = ai_map.get(rec.id)
                    if ev is not None:
                        rec.groups, rec.ai = list(ev[0]), ev[1]
            return ColumnDecision(col=cc.col, ok=True, chars=recs)

        out = [_decide_column(cc, rmap, ai_map) for cc in match.columns]
        # 备选切法的列（见 `alt_columns` 参数）：格 id 与主切法同号，按 id 取的 5-b 候选、AI 证据不并
        alt_out = ([carry_alt_id([_decide_column(cc, {}, {})], [cc])[0] for cc in match.alt_columns]
                   if p.alt_columns and match.alt_columns else [])
        return {"context_decision": PageDecision(
            page=page, strategy=p.strategy,
            corpus_fingerprint=p.corpus_fingerprint, columns=out,
            **({"alt_columns": alt_out} if alt_out else {}))}
