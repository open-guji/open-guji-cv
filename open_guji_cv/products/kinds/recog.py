"""Step5 识别层的产物：`glyph_match`（库匹配）等。

原 Step5-c `ocr_candidates`（OCR 候选）这一步与产物种类已删（2026-10-18，sheldon 定）；
`PageOcr`/`ColumnOcr`/`OcrRec` 模型留着，只当类型用：下游几步与 `gold.v2_align` 等函数
仍收一个 `ocr` 参数（恒传 None），老产物文件也还能按这个模型读。

都是 **numeric**：逐字位存判决与候选，图块本身仍在 `char_patch` 缓存里。
归一图（64×64 {0,1}）不单独立产物——它是 `normalize_patch` 的确定性输出，
现算只要几毫秒，存了反而多一份要失效的东西（设计 §3.8「数值长期、图像即算」）。

## 为什么 `glyph_match` 的指纹要带库指纹

`GlyphMatcher` 查的是 `output/glyph.db`，那是**外部可变状态**：库长大了、
某个条目改判了，同一张图块的判决就会变，而 Step 的代码、参数、上游产物
一个都没动。指纹里不带它，产物就永远显示 fresh、拿着过期判决往下走。
所以 `GlyphMatchStep` 把库的**内容指纹**（四表的条数/rowid/时间戳；2026-09-20 前是
`(mtime, size, 条目数)`）摘进参数，见那一步的 `db_fingerprint()`。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_serializer

from ...utils.cjk_compat import fold_compat

from ...core.decide_names import ADMIT_STEP_ACTIVE
from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind
from ..alt_id import alt_by_col


def _fold_char(cls, v):
    """产物里的字一律不含兼容汉字（福 U+FA1B → U+798F，见 utils/cjk_compat）。"""
    return fold_compat(v) if isinstance(v, str) else v


class CandidateMatch(BaseModel):
    """`CharRec.cand_variants` 里某一个候选试切字块的库匹配结果（Step5-a）。

    字段是 `MatchRec` 的精简版——只取候选选择用得上的几项，不重复
    `matched_id`/`guard`/`n_verified` 这类审计细节（真要看，落定后
    `chosen` 那条自然会走一遍完整 `MatchRec`）。`(side, cand_idx)` 与
    `CharRec.cand_variants` 对应元素相同的一对才是同一候选——`cand_idx`
    单独不唯一，见 `CandidatePatch` 的说明。
    """
    side: str                                # above | below，见 CandidatePatch
    #: 候选试切在 `CharRec.cand_variants` 里的序号（与 `side` 一起才唯一）
    cand_idx: int
    verdict: str                             # same | unsure | diff
    #: same 档认出的字；unsure／diff 为 None
    char: str | None = None
    #: 首位的覆盖分（库匹配分，0–1）
    cov: float = 0.0
    #: 首位的最大窗口分（覆盖分的辅助量）
    wmax: float = 0.0
    candidates: list[tuple[str, float]] = Field(default_factory=list)
    """unsure 档没有单一 `char` 时的候选池（字 → cov，降序，最多几个见
    `GlyphMatchParams.max_candidates`）。Step7「切分裁决」板块靠它才不用
    在 `char is None` 时只能显示一个问号——见该模块头 2026-09-11 补记。"""


    _fold_char = field_validator("char", mode="after")(_fold_char)

class MatchRec(BaseModel):
    """一个字位对库的匹配判决（沿用 `clustering.match.MatchResult` 的语义）。"""
    id: str                                  # book:page:col:slot[a|b]
    #: 格号（列内第几格，从 1 起）
    slot: int
    #: 夹注半格 a／b；整格为 None
    sub: str | None = None
    verdict: str                             # same | unsure | diff
    char: str | None = None                  # same 档继承的 surface char
    matched_id: str | None = None            # same 档命中的库条目
    #: 首位的覆盖分（库匹配分，0–1；CNN 判官时是融合分）
    cov: float = 0.0
    #: 首位的最大窗口分（覆盖分的辅助量）
    wmax: float = 0.0
    #: 候选池 [(字, 分)…]，降序，最多 `GlyphMatchParams.max_candidates` 个；unsure 档靠它给第四步与审阅页
    candidates: list[tuple[str, float]] = Field(default_factory=list)
    #                                        # unsure 档：字 → cov 先验，降序
    guard: str | None = None                 # never_match | conflict
    #: 库首位候选（`candidates[0]`）的分是哪条刻例（instance_id）给的；首位不是库里验到的（对家补进、库外首位）或没命中时为 None，None 时整个键不落盘
    cand_id: str | None = None
    #: 库里这个字已确认的刻例数（判 same 时的佐证）
    n_verified: int = 0
    via: str | None = None                   # same 档的来源：None = 匹配器直接判；"consensus:<n>" = 共识升档（见 steps/glyph_match.consensus_same）；unsure 档的 "borrowed:<条目 id>" = 只有借来的刻例判了 same、降一档（共享方案 S6）
    cand_variants: list[CandidateMatch] = Field(default_factory=list)
    """`char_index` 里同字位 `CharRec.cand_variants` 每个候选试切字块各自的
    库匹配结果；空列表 = 该字位两侧都是单一候选，见 `CharRec.cand_variants`
    的说明。用于 Step7「切分裁决」板块给人看「选这个切法，库认得出来吗」。"""
    near_shape: dict | None = None
    """近形决胜证据（`clustering.near_shape`，Step5-a `near_shape` 参数开了才有）：字对、胜者或
    弃权理由、局部分 s、库内留一正确率、差异区域外接框。为 None 时**不落盘**（见下），
    没开这项的产物逐字节不变。"""

    stage: dict | None = None
    """库匹配之后分段判定的证据（`steps.glyph_stages`，Step5-a `stages` 参数开了、这一格被分流才有）：
    `route`（near_group／weak）、首位字、近邻一致度、对家、注册组，5a.2 各组字形方法的留痕 `shape`，
    在这一步定了字的记 `final`（哪一段）。为 None 时不落盘。"""

    agree: dict | None = None
    """近邻一致度证据（`steps.glyph_agree`，Step5-a `agree` 参数开了才有）：`{k, model, cands: {字: {a, nn, n, cnn, cov}}}`，
    候选前几个字各自的一致度 a、最近刻例 CNN 原始余弦 nn、刻例数 n、精验最高 CNN 分与覆盖分。为 None 时不落盘。"""

    open_set: dict | None = None
    """库外反证（`steps.glyph_openset`，Step5-a `open_set` 参数开了、这一格判过 same 才有）：`{model, claim, s_claim, oos: [字, 分], lead}`，
    r5 全字表上被认成的字 claim 的余弦、库里没有的字里最高的那个、两者之差。被它降成 unsure 的格另有 `demoted: true`
    （`guard` 暂写 never_match，但对家不在库里，按本栏区分）与 `cand_added`（补进候选的库外首位字）。为 None 时不落盘。"""

    img_self: list | None = None
    """按图摘自证（cv ≥ 12-25，CV3）：本格自己的刻例（同图副本，不论来路）从库里摘掉后才比。**None＝没查，不落盘**（旧包、匹配器没装来路表、
    GUJI_IMG_SELF=0）；`[]`＝查过没命中；`[[刻例号, "machine"|"other"], …]`＝被摘掉的同图刻例（machine＝机器／AI 来路，other＝人裁或不明），写全。
    首选（`cand_id`）不在这里面才算库里的独立依据；`cand_id` 缺省（首选不是库里验到的）本来就不是库刻例依据。"""
    img_self_top: list | None = None
    """摘之前相似度最高的被摘刻例 `[字, 分]`，只在它本来是库首位（分高于摘后库里最高分）时才有；没有不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_unset_near_shape(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("img_self") is None:
            d.pop("img_self", None)
        if isinstance(d, dict) and d.get("img_self_top") is None:
            d.pop("img_self_top", None)
        if isinstance(d, dict) and d.get("open_set") is None:
            d.pop("open_set", None)
        if isinstance(d, dict) and d.get("near_shape") is None:
            d.pop("near_shape", None)
        if isinstance(d, dict) and d.get("agree") is None:
            d.pop("agree", None)
        if isinstance(d, dict) and d.get("stage") is None:
            d.pop("stage", None)
        if isinstance(d, dict) and d.get("cand_id") is None:
            d.pop("cand_id", None)
        return d


    _fold_char = field_validator("char", mode="after")(_fold_char)

class ColumnMatch(BaseModel):
    #: 列号
    col: int
    #: 这一列认字有没有跑成
    ok: bool = True
    #: 没跑成时的原因
    error: str | None = None
    #: 本列各格的判决，按格号
    chars: list[MatchRec] = Field(default_factory=list)
    #: 备选列的号（a1、a2…；row_segment `alt_k` 一列多份备选时由第二步给，逐步原样带下来）。主切法的列、只有一份备选的旧产物为 None，**不落盘**。
    alt_id: str | None = None

    @model_serializer(mode="wrap")
    def _drop_none_alt_id(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("alt_id") is None:
            d.pop("alt_id", None)
        return d


class PageMatch(BaseModel):
    #: 页号
    page: int
    db_fingerprint: str = ""                 # 判决是对**哪个库**做的，见模块头
    #: 各列（主切法）
    columns: list[ColumnMatch] = Field(default_factory=list)

    alt_columns: list[ColumnMatch] = Field(default_factory=list)
    """备选切法（row_segment `alt_cut`，2026-11-03）：格位表与图不合的列另切一份不带先验的格网，Step4/5 照样裁、认，
    由 align_ref 坐标对位挑和整理本吻合多的那份（`PageAlignRef.alt_cols`）。不和 `columns` 混放——`.column(col)`
    只取第一个同号列。空表**不落盘**（见下），没开 `alt_cut` 的产物逐字节不变。"""

    img_self_report: bool = False
    """本页是否开了 `GUJI_IMG_SELF_REPORT=1`（cv 12-25，CV3）：开了才在各格 `MatchRec` 里写 `img_self`／`img_self_top`；False 不落盘
    （缺省产物与改前逐字节相同）。开关不进指纹，开不开的包指纹相同，靠这一栏认。"""

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("img_self_report"):
            d.pop("img_self_report", None)
        if isinstance(d, dict) and not d.get("alt_columns"):
            d.pop("alt_columns", None)
        return d

    def with_alt(self, cols, alt_id=None):
        """把 `cols` 里列号的列换成备选那份的副本（align_ref 试算、seed_admit 取选中份共用）；`cols` 空就原样返回。"""
        cols = set(cols or ())
        if not cols:
            return self
        alt = alt_by_col(self.alt_columns, alt_id)
        return self.model_copy(update={"columns": [alt.get(c.col, c) if c.col in cols else c for c in self.columns],
                                        "alt_columns": []})

    def column(self, col: int) -> ColumnMatch | None:
        return next((c for c in self.columns if c.col == col), None)


class OcrRec(BaseModel):
    id: str
    slot: int
    sub: str | None = None
    topk: list[tuple[str, float]] = Field(default_factory=list)
    #                                        # (字, prob)，已含简→繁扩展
    engine: str = ""
    error: str | None = None
    """这一格识别本身失败的原因（2026-09-26 加，原 `steps/ocr_candidates.py` 写，该步已删）。
    `topk` 为空且这个字段也是 None：正常跑完但引擎没吐出候选；这个字段非空：
    `rec_topk` 对这一格抛了异常，`ocr_candidates.py` 拿它算整页失败率的分子。"""


class ColumnOcr(BaseModel):
    col: int
    ok: bool = True
    error: str | None = None
    chars: list[OcrRec] = Field(default_factory=list)


class PageOcr(BaseModel):
    page: int
    engine: str = ""
    columns: list[ColumnOcr] = Field(default_factory=list)

    def column(self, col: int) -> ColumnOcr | None:
        return next((c for c in self.columns if c.col == col), None)


class RareCand(BaseModel):
    """一个候选字 + 打分（`clustering.rare_panel.rare_for` 的原样输出，字段照抄
    ——释义/IDS/频次等修饰留给调用方按需现算，产物只存候选本身与融合分）。"""
    #: 候选字
    char: str
    #: 融合分（越大越像；各源分数融合后的值，不是概率）
    score: float = 0.0
    font: str = ""          # 命中来源：某字体文件名 | "cnn"


    _fold_char = field_validator("char", mode="after")(_fold_char)

class RareRec(BaseModel):
    #: 格 id，`书:页:列:格[a|b]`（同 3a `MatchRec.id`）
    id: str
    #: 格号（列内第几格，从 1 起）
    slot: int
    #: 夹注半格 a／b；整格为 None
    sub: str | None = None
    #: 候选，按分降序，最多 k 个
    candidates: list[RareCand] = Field(default_factory=list)


class ColumnRare(BaseModel):
    #: 列号
    col: int
    #: 这一列有没有跑成
    ok: bool = True
    #: 没跑成时的原因
    error: str | None = None
    #: 本列各格
    chars: list[RareRec] = Field(default_factory=list)


class PageRare(BaseModel):
    #: 页号
    page: int
    model_fingerprint: str = ""      # checkpoint + 模板集指纹，见 steps.rare_candidates
    #: 这一页各候选源各出了多少条（`{"emb": 3400, "cnn": 12, ...}`）。
    #: 2026-09-17 加：此前产物里看不出哪一路干了活，北行日錄整条 embedding 路
    #: 静默死掉、候选全由分类头独撑，是靠逐条数 `font` 字段才反推出来的。
    #: 正常刻本页应当以 `emb` 为主；`emb` 为 0 就是那一路又死了，立刻查。
    sources: dict[str, int] = Field(default_factory=dict)
    #: 各列
    columns: list[ColumnRare] = Field(default_factory=list)

    def column(self, col: int) -> ColumnRare | None:
        return next((c for c in self.columns if c.col == col), None)


class GroupRec(BaseModel):
    """词典严格异体分组（方案§三 `groups`）：组内是同一个字的不同写法。"""
    #: 分组 id，`AiRankItem.group` 引用它。
    id: str
    #: 组内成员字（同一个字的不同写法）。
    members: list[str] = Field(default_factory=list)
    why: str = ""                            # 异体关系依据（词典来源）


class AiDropReason(BaseModel):
    """AI 排除某候选的理由（`AiEvidence.drop` 的展开，卡片「排除项」展开显示）。"""
    #: 被排除的候选字。
    c: str
    #: 排除理由（人读一句话）。
    why: str = ""


class AiRankItem(BaseModel):
    """AI 对某个词典分组的排序打分（`AiEvidence.rank` 的一项）。"""
    group: str                               # 对应 GroupRec.id
    #: 该分组的 AI 概率打分。
    p: float = 0.0
    #: 打分理由（人读一句话）。
    why: str = ""


class AiEvidence(BaseModel):
    """Step6 AI 判断层证据（方案-词典加AI接入管线 §三；只对「问过 AI」的
    格有——图像两路不一致或缺一路的格，北行约 11%）。

    字段缺失（`DecisionRec.ai is None`）时卡片按老逐像素行为走，不显示
    AI 部分——四庫等书至今没有接这段。
    """
    runs: int = 0                            # 跑了几次；排除取并集、放行要各次一致
    drop: list[str] = Field(default_factory=list)          # 各次都排除的候选（并集）
    drop_why: list[AiDropReason] = Field(default_factory=list)   # 排除理由（卡片展开用）
    rank: list[AiRankItem] = Field(default_factory=list)   # 按 p 降序的分组排序
    confidence: str = ""                     # 高 | 中 | 低
    #: AI 认为需要人看的原因；空＝没有。
    need_human: str = ""
    conflict_with_img: bool = False          # AI 首组不含图像共识 → 卡片标「疑似刻本讹字/整理本改字」
    #: 各次运行首组的代表字，长度 == runs；只在 runs>=2 且互不一致时才有分辨意义
    #: （**2026-09-27 C 道暂拟**：方案 §三 原定稿没有这个字段，卡片要标「两次
    #: 运行首组不一致」需要它，已 cross 给 D-Step6/H 确认字段名与是否并入导出脚本）
    runs_top: list[str] = Field(default_factory=list)
    #: 本次 AI 判断所用模型与证据文件的指纹，换了就过期。
    fingerprint: dict[str, str] = Field(default_factory=dict)


class DecisionRec(BaseModel):
    """一个字位的最终定字 + 证据（Step6）。"""
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    char: str | None = None                  # None = 弃权，落回人审
    #: 首位与次位的融合分差，门槛判放行用。
    margin: float = 0.0
    source: str = ""                         # db_same | context | prior | none
    #: 首位是否靠上下文才定下。
    used_context: bool = False
    #: 候选与融合分 `[(字, 分)…]`，按分降序。
    ranked: list[tuple[str, float]] = Field(default_factory=list)
    llm_suggestion: str | None = None
    """线上外部大模型给的候选内答案（未过门槛时才会问，见 context_decide
    模块头【2026-09-10】）。只调 `ranked` 顺序，不参与 `char`/`source`——
    是否采信仍由人审决定，这个字段只是给审阅界面一个「模型觉得是这个」
    的提示。None＝没问过，或问了但答案不在候选内／解析失败。"""
    #: 词典严格异体分组（组内是同一个字的不同写法）。
    groups: list[GroupRec] = Field(default_factory=list)
    ai: AiEvidence | None = None
    """Step6-AI 三层证据里的判断层（方案 §三）。只加可选字段，不改既有字段
    （2026-09-26 并行分工 §65 定的口径），四庫等未接这段的书留空。"""

    #: 弃权标记：`ctx_empty`＝上下文为空（列首或前文都没定），margin 只来自先验，不当上下文证据放行。None＝没有（不落盘）。
    abstain: str | None = None

    @model_serializer(mode="wrap")
    def _drop_none_abstain(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("abstain") is None:
            d.pop("abstain", None)
        return d


    _fold_char = field_validator("char", mode="after")(_fold_char)

class ColumnDecision(BaseModel):
    #: 列号。
    col: int
    #: 这一列是否判成功。
    ok: bool = True
    #: 失败原因；成功为 `None`。
    error: str | None = None
    #: 本列各字位的裁决。
    chars: list[DecisionRec] = Field(default_factory=list)
    #: 备选列的号（同 `ColumnMatch.alt_id`：a2 起才有，主切法的列与第一份备选为 None，**不落盘**）。
    alt_id: str | None = None

    @model_serializer(mode="wrap")
    def _drop_none_alt_id(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("alt_id") is None:
            d.pop("alt_id", None)
        return d


class PageDecision(BaseModel):
    #: 页号。
    page: int
    #: 本页用的裁决策略名。
    strategy: str = ""
    corpus_fingerprint: str = ""             # 裁决是用**哪份语料**做的，见 context_decide
    #: 各列裁决。
    columns: list[ColumnDecision] = Field(default_factory=list)
    alt_columns: list[ColumnDecision] = Field(default_factory=list)
    """备选切法的列的裁决（context_decide `alt_columns` 开着才有；空不落盘）。"""

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("alt_columns"):
            d.pop("alt_columns", None)
        return d

    def with_alt(self, cols, alt_id=None):
        """`cols` 里的列换成备选那份；没有备选裁决的列丢掉（同老的 DROP 口径）。"""
        cols = set(cols or ())
        if not cols:
            return self
        alt = alt_by_col(self.alt_columns, alt_id)
        return self.model_copy(update={"columns": [alt[c.col] if c.col in cols and c.col in alt else c for c in self.columns
                                                   if c.col not in cols or c.col in alt],
                                        "alt_columns": []})

    def column(self, col: int) -> ColumnDecision | None:
        return next((c for c in self.columns if c.col == col), None)


class AdmitRec(BaseModel):
    """一个字位的进库裁决 + 证据（C1）。进库本身走 Event → glyphdb_admit。"""
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    #: 是否自动放行；假＝落人审。
    admit: bool = False
    channel: str | None = None          # match_solo | match_solo_ocr | context | ...
    char: str | None = None             # 这一格的字：刻本字形（照录图上的形）。全流程只有这一个字
    # 2026-09-26 起没有「读法」（reading）字段：用户定「所有地方都用字形」。老产物里的 reading 键读入时忽略。
    provenance: str = ""                # match | align | context —— 设计 §3.2 分级
    #: 疑问码（送审时给审阅页的线索，如 `symbol`）。
    doubts: list[str] = Field(default_factory=list)
    #: 放行或送审所依据的证据（通道、各路分数、整理本字等原样记录）。
    evidence: dict = Field(default_factory=dict)
    # P3a-2（2026-11-28）收尾直接写的送审原因：只写第四步名下的值（manager pending_reasons.yaml owner=CV4），别的 None（manager 判）；
    # form_src＝选形来源 lib|ref|group|code_table|human。三项 None 不落盘，旧产物与不写的格逐字节不变。
    #: 收尾直接写的送审原因（只写第四步名下的值，别的 `None`）；不写不落盘。
    pending_reason: str | None = None
    #: 送审原因的补充说明；`None` 不落盘。
    pending_reason_detail: str | None = None
    #: 送审原因的细分型（P01：no_top／shift／codepoint／near／other；GUJI-788 #41，不动 detail）；`None` 不落盘。
    pending_reason_kind: str | None = None
    #: 选形来源：`lib`｜`ref`｜`group`｜`code_table`｜`human`；`None` 不落盘。
    form_src: str | None = None

    @model_serializer(mode="wrap")
    def _drop_none_final(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("pending_reason", "pending_reason_detail", "pending_reason_kind", "form_src"):
                if d.get(k) is None:
                    d.pop(k, None)
        return d

    _fold_char = field_validator("char", mode="after")(_fold_char)

class ColumnAdmit(BaseModel):
    #: 列号。
    col: int
    #: 这一列是否判成功。
    ok: bool = True
    #: 失败原因；成功为 `None`。
    error: str | None = None
    #: 本列各字位的放行裁决。
    chars: list[AdmitRec] = Field(default_factory=list)


class PageAdmit(BaseModel):
    #: 页号。
    page: int
    #: 本页自动放行的格数。
    n_auto: int = 0
    #: 本页落人审的格数。
    n_review: int = 0
    n_excluded: int = 0        # 命中排除名单（图块切坏/非字）：不进库也不出审查卡
    #: 各列放行裁决。
    columns: list[ColumnAdmit] = Field(default_factory=list)
    #: alt_select="admit"：准入后定下改用备选切法的列；空不落盘。形状两种：`[列]`（旧形状，读作都用 a1）与 `{列: alt_id}`
    #: （一列有多份备选、第四步挑了 a2／a3 时，跨板块接口第二节）。全 a1 一律落成 `[列]`，没开 `alt_k` 的产物逐字节不变。
    #: 读一律用 `products.alt_id.alt_cols_map`。
    alt_cols: "list[int] | dict[int, str]" = Field(default_factory=list)
    #: `seed_admit.alt_pick_k` 影子（`alt_pick_swap` 关）：一列多份备选挑路**会选**的 `{列: alt_id}`，只记不换（换列仍按 a1）；空不落盘。
    alt_shadow: dict[int, str] = Field(default_factory=dict)
    n_code_fix: int = 0        # pua_code_table：按私用码表改了字的格数；0 不落盘
    n_code_mismatch: int = 0   # pua_code_table：这一遍之后放行字仍≠码表字的格数（人裁与码表冲突等）；0 不落盘
    n_seed: int = 0            # 冷启动种子（provenance=seed，不算人裁）仍放行的格数，单列统计；0 不落盘（CV4 12-14）
    trail_untracked: int | None = None   # final_gate 检出未经 traced 的改动格数；None 不落盘，0 落盘以区分新旧产物

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("alt_shadow"):
            d.pop("alt_shadow", None)
        if isinstance(d, dict) and not d.get("alt_cols"):
            d.pop("alt_cols", None)
        elif isinstance(d, dict) and isinstance(d.get("alt_cols"), dict):
            ac = d["alt_cols"]
            d["alt_cols"] = (sorted(int(k) for k in ac) if all((v or "a1") == "a1" for v in ac.values())
                             else {str(k): v for k, v in sorted(ac.items(), key=lambda kv: int(kv[0]))})
        for k in ("n_code_fix", "n_code_mismatch", "n_seed"):
            if isinstance(d, dict) and not d.get(k):
                d.pop(k, None)
        if isinstance(d, dict) and d.get("trail_untracked") is None:
            d.pop("trail_untracked", None)
        return d

    def column(self, col: int) -> ColumnAdmit | None:
        return next((c for c in self.columns if c.col == col), None)


class AlignRec(BaseModel):
    """一个字位的整理本对齐结果（Step5-d，四路证据里的文本那一路）。

    `align_char` 是过闸对齐后语料在这一位给出的字（原 `gold.v2_align.GoldChar.reading`
    的来源），`align_op`/`ref_run` 是对齐段的性质与长度——分层读，`replace` 段
    比 `equal` 段可疑。只收过采信闸的位（同 `clustering.align_label.label_page`
    的闸：`equal` 全收，等长 `replace` 段长 ≤3 且被 `equal` 夹住），插入/删除/
    不过闸的位不出现在这里。
    """
    id: str                                  # book:page:col:slot[a|b]
    #: 列号。
    col: int
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    #: 对齐后整理本在这一位给出的字。
    align_char: str
    align_op: str                            # equal | replace
    #: 所在对齐段的长度（`replace` 段比 `equal` 段可疑）。
    ref_run: int = 1
    #: 页级补位来源（`page_fill`｜`title_whole`）；空＝现役 8-gram 对位，不落盘（旧产物逐字节不变）。
    src: str = ""
    #: 这一位的整理本字是简体转繁转出来的（`utils.ref_script`，册配置 `references[].script` 开了才有；False 不落盘，旧产物逐字节不变）。
    #: 转出的字只用于对位，不能单独决定字形：`seed_admit.ref_conv_hold` 要字形库那一路证据。
    conv: bool = False

    @model_serializer(mode="wrap")
    def _drop_empty_src(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            if not d.get("src"):
                d.pop("src", None)
            if not d.get("conv"):
                d.pop("conv", None)
        return d


class CoordRec(BaseModel):
    """按坐标对位的一格（`align: coord`，2026-09-28 overview#195，见 `steps/align_ref_coord`）。

    `ref_char=""` 表示整理本在这一位是**空格**（印章/污点切出来的假格、行首缩进位）。
    不进任何准入通道——只供印章污损格的默认字、人审卡显示、对照报告用。"""
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列号。
    col: int
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    #: 坐标对位给出的整理本字；空串＝整理本这一位是空格。
    ref_char: str
    row: float = 0.0                         # 几何行号（1 起，格中心 y / period + 0.5）


class ColRefLen(BaseModel):
    """整理本某一列的字数（`PageAlignRef.col_ref_len` 的值）。`n` 是 None 就是「不知道」（绝不写 0），`src` 说明来由或原因。"""
    #: 整理本这一列的字数 = n_c + n_a + n_b（含缺字占位 □〓▣■；空格位、标点不算）；不知道＝None。
    n: int | None = None
    #: 正文字数；夹注右行（a）字数；夹注左行（b）字数。n 是 None 时都是 None；光盘版夹注 a/b 是猜的切法，n_a、n_b 写 None。
    n_c: int | None = None
    n_a: int | None = None
    n_b: int | None = None
    #: 这一列对上的整理本行号（整理本行表的下标；逐列本与光盘版一行＝刻本一列）。n 是 None 时一般也是 None；整理本空列（n=0）写 line 加 n=None。
    line: int | None = None
    #: 与上一个有 `line` 的列之间，整理本跳过的行里一共有多少个字位（那些行的 n 之和；整理本空列 n=0 不计）。
    #: 0＝两列在整理本里紧挨着；>0＝整理本在这两列之间还有字、这一页没有对应的列（漏切，或整理本多出一段）。
    #: 第一个有 `line` 的列、或上一列没有 `line` 时是 None；行号倒退（`line` 不比上一列大）也是 None（不是紧挨的次序，不判）。
    skip_before: int | None = None
    #: 来由：`coord`／`coord_dp`／`coord_pair`（该列走了坐标对位，n 取对上的整理本行）；n 为 None 时是原因（列退回原因、整理本不分行等）。
    src: str = ""


class PageAlignRef(BaseModel):
    #: 页号。
    page: int
    #: 这一页整理本是否锚定上。
    anchored: bool = False
    corpus_fingerprint: str = ""             # 对齐是用哪份整理本做的，见 align_ref 模块头
    note: str = ""                           # 未锚定时的原因（人读一句话）
    n_grams: int = 0                         # 锚定失败时的判据明细，见 align_eval.AnchorDiag
    n_votes: int = 0                         # ——四个都是 0 表示锚定在 8-gram 投票之前就
    vote_frac: float = 0.0                   #   已经放弃（候选太少/没有产物/语料读不到），
    dominance: float | None = None           #   不是投票判据本身没过线
    #: 8-gram 对位得出的整理本字（只收过采信闸的位）。
    chars: list[AlignRec] = Field(default_factory=list)
    n_lib_dropped: int = 0                   # 被「库证据闸」拦下的 replace 位数（align_ref 模块头 2026-09-22）
    witness_strategy: str = "legacy"         # 多证人合并策略（align_ref 模块头 2026-09-27，任务书 D-多证人对齐策略）
    n_witnesses: int = 1                     # 这一页参与合并的证人数（legacy 恒 1）
    anchor_via: str = "ngram"                # "ngram"=常规 8-gram 投票过线；"uncontested"=低票兜底；"merged"=近簇合并（anchor_merge_gap）；"neighbor"=借邻页外推（anchor_neighbor）
                                              # （align_ref 模块头「低票兜底」一节，任务书 D-align_ref锚定召回-全唐文）
    # 按坐标对位（`AlignRefParams.coord`，overview#195）。与上面 `chars` 互不影响：
    #: 按坐标对位的整理本字，与 `chars` 互不影响。
    coord: list[CoordRec] = Field(default_factory=list)
    coord_cols: list[int] = Field(default_factory=list)        # 走了坐标对位的列
    coord_fallback: dict[str, str] = Field(default_factory=dict)   # 退回的列 → 原因（键是列号字符串）
    coord_note: str = ""                                        # 整页没走坐标对位时的原因
    coord_conflict_ids: list[str] = Field(default_factory=list)  # 因「与现役对位冲突」退回的列里，坐标字≠现役 equal 字的格（全记，不止第一格；坐标判空的不计）
    alt_cols: list[int] = Field(default_factory=list)  # row_segment `alt_cut`：改用备选切法的列（下游读这些列一律读 alt_columns）；空不落盘
    # `AlignRefParams.alt_select="admit"`（第 9 轮，史记）：align_ref 不挑列，只出候选列与备选那份坐标对位，
    # 由 seed_admit 两套都准入后按列定（见 `products.alt_view`）。空不落盘。
    #: 备选切法的候选列（`alt_select=admit`，由收尾两套都准入后按列定）。
    alt_cand: list[int] = Field(default_factory=list)
    #: 候选列按备选切法重做的坐标对位。
    alt_draft: "AltDraft | None" = None
    #: 一列多份备选（row_segment `alt_k`，`AlignRefParams.alt_more`）：a2 起每份的候选列与备选坐标对位 `{alt_id: AltMore}`；a1 仍在
    #: `alt_cand`／`alt_draft`。空不落盘。
    alt_more: "dict[str, AltMore]" = Field(default_factory=dict)
    # 册配置 `reference_profile` 声明的本页参照形态（参校本属性 B 块，2026-11-08）：`"none"`（无参照，不对位）／
    # `"text"`（不分行全文，不做坐标对位）；column 与未声明为空、不落盘（旧书产物逐字节不变）。
    # 下游（seed_admit、manager）认这个字段，不认 note 文字。
    #: 册配置声明的本页参照形态：`none`（无参照）｜`text`（不分行全文）；空＝未声明。
    ref_kind: str = ""
    #: 册配置了整理本（没声明 `reference_profile: none`）却读不到文本：是管线缺件（待审原因 C01 stage_missing:ref_corpus），
    #: 不是「设计上没有参校」（后者写 `ref_kind="none"`）。False 不落盘（GUJI-788，2026-12-12）。
    ref_unreadable: bool = False
    # 册配置 `reference_profile` 列级 none 段在本页声明的无参照列（2026-11-28）：这些列不出对位字；空不落盘。
    #: 册配置声明本页无参照的列（不出对位字）。
    none_cols: list[int] = Field(default_factory=list)
    # `AlignRefParams.coord_ref_hint`（GUJI-767）：`coord_dp*` 对位得出、但没有字形证据所以不给 `coord` 的整理本字
    # {格 id → 整理本字}。只作点校候选，不是放行证据（下游不得据此放行）；关着或空不落盘。
    #: 有对位但无字形证据、不给 `coord` 的整理本字 `{格 id: 字}`；只作点校候选，不是放行证据。
    ref_hint: dict[str, str] = Field(default_factory=dict)
    # 补缺字参校本（册配置 `references[].use: fill`，GUJI-778 2026-11-30）：主参校本在这格是缺字占位（〓／▣／□／私用码）、
    # 补缺本按上下文找到的字 {格 id → RefFillRec}。只作点校候选，不是放行证据；没配补缺本或空不落盘。
    #: 主参校本缺字位上补缺本给的字 `{格 id: RefFillRec}`；只作点校候选，不是放行证据。
    ref_fill: dict[str, "RefFillRec"] = Field(default_factory=dict)
    #: 格级参校成因 `{格 id: blank|missing|diff|none|gap}`（`page_fill`／`title_whole_match`／`gap_hint` 开着才出）：blank＝参校本这一位是〓／□，
    #: missing＝参校脱字，diff＝参校字与机器字不同，none＝没找到参校字，gap＝两侧实锚、格数＝参校字数的缺口区按位置给的字（`gap_hint`，只作候选）。页级的 `ref_kind` 是另一回事（本页参照形态）。空不落盘。
    cell_ref_kind: dict[str, str] = Field(default_factory=dict)
    #: 整理本每列的字数 `{列号字符串: ColRefLen}`（2026-12-22，GM2 换包拦截要的「整理本该有几个字」）。只给走了坐标对位的列写整数 n，
    #: 其余（列退回、没对上、夹注单行段、本列有圈号格……）写 n=None 加原因；没写这一列＝没覆盖，一样「判不出」。空不落盘。
    col_ref_len: dict[str, ColRefLen] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("alt_cols", "alt_cand", "alt_draft", "alt_more", "ref_kind", "ref_unreadable", "ref_hint", "none_cols", "ref_fill", "cell_ref_kind", "col_ref_len"):
                if not d.get(k):
                    d.pop(k, None)
        return d


class RefFillRec(BaseModel):
    """补缺本在主参校本缺字位上给的字（`PageAlignRef.ref_fill`，GUJI-778）。"""
    #: 补缺本这一位的字（补缺本原字形，不归一）。
    char: str
    #: 哪份补缺本（`references[]` 的 label，没有写 file）。
    src: str
    #: 上下文里对上的字数（两边各取至多 8 字，异体归一后比）。
    match: int
    #: 上下文里参与比的字数（不含别的缺字位）。
    ctx: int


class AltDraft(BaseModel):
    """候选列按备选切法重做的坐标对位（只含候选列）：合并方式见 `products.alt_view.merge_alt`。"""
    #: 备选切法下的坐标对位（只含候选列）。
    coord: list[CoordRec] = Field(default_factory=list)
    #: 备选下走了坐标对位的列。
    coord_cols: list[int] = Field(default_factory=list)
    #: 备选下退回的列 → 原因。
    coord_fallback: dict[str, str] = Field(default_factory=dict)
    #: 备选下因与现役对位冲突退回的列里，坐标字≠现役 equal 字的格 id。
    coord_conflict_ids: list[str] = Field(default_factory=list)
    #: 不分行参照（`ref_kind="text"`，脉经 `alt_nojz`，2026-11-19）：候选列按备选切法重做的 8-gram 对位字（只含候选列）。
    #: 坐标对位的书恒空、不落盘（产物逐字节不变）。
    chars: list[AlignRec] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _drop_empty_chars(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("chars"):
            d.pop("chars", None)
        return d


class AltMore(BaseModel):
    """a2 起一份备选的候选列与备选坐标对位（`PageAlignRef.alt_more[alt_id]`）；`draft` 与 `alt_draft` 同形。"""
    cand: list[int] = Field(default_factory=list)
    draft: AltDraft | None = None


PageAlignRef.model_rebuild()


GLYPH_MATCH = register_kind(ProductKindSpec(
    id="glyph_match", title="3a 库匹配判决", storage="numeric", unit="cell",
    schema=PageMatch, coord_space=COLUMN_PX))

RARE_CANDIDATES = register_kind(ProductKindSpec(
    id="rare_candidates", title="（旧）生僻字候选", storage="numeric", unit="cell",
    schema=PageRare, coord_space=COLUMN_PX))

CONTEXT_DECISION = register_kind(ProductKindSpec(
    id="context_decision", title="Step6 上下文定字", storage="numeric", unit="cell",
    schema=PageDecision, coord_space=COLUMN_PX))

SEED_ADMIT = register_kind(ProductKindSpec(
    id=ADMIT_STEP_ACTIVE, title="C1 进库准入裁决（收尾 char_decide）", storage="numeric", unit="cell",
    schema=PageAdmit, coord_space=COLUMN_PX))

ALIGN_REF = register_kind(ProductKindSpec(
    id="align_ref", title="Step5-d 整理本对齐", storage="numeric", unit="cell",
    schema=PageAlignRef, coord_space=COLUMN_PX))
