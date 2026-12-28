"""Step 基类、注册表、RunContext。

Step 是薄适配层：`run_page` 里调现有算法函数，把结果装进产物 schema 返回；
图像只经 `ctx.cache` 走缓存，Step 自己不写图像产物（设计 §3.8）。
注册方式沿用 `clustering/context_step.py` 的 STRATEGIES：模块级字典 + 装饰器。
"""

from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from collections import OrderedDict
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import numpy as np
from pydantic import BaseModel

from .spec import GateSpec, ProductKindSpec, StepSpec, page_key
from .table_cols import is_table_col
from ..utils.image_io import imread

if TYPE_CHECKING:
    from .book import BookSpec
    from ..products.cache import ImageCache
    from ..products.store import ProductStore


# ── 注册表 ───────────────────────────────────────────────────────────
class _AliasDict(dict):
    """注册表：收尾步旧名 `seed_admit` 当 `char_decide`（P3a-3，2026-11-28 改名；过渡期旧名照样查得到，撤旧名前先通知）。
    只影响按键查（`[]`／`in`／`get`），遍历、`keys()` 只有新名。"""

    def _canon(self, k):
        from .decide_names import canonical_step
        return canonical_step(k) if isinstance(k, str) else k

    def __missing__(self, k):
        c = self._canon(k)
        if c != k and dict.__contains__(self, c):
            return dict.__getitem__(self, c)
        raise KeyError(k)

    def __contains__(self, k):
        return dict.__contains__(self, k) or (self._canon(k) != k and dict.__contains__(self, self._canon(k)))

    def get(self, k, default=None):
        try:
            return self[k]
        except KeyError:
            return default


STEPS: dict[str, "Step"] = _AliasDict()
KINDS: dict[str, ProductKindSpec] = _AliasDict()


def register_kind(kind: ProductKindSpec) -> ProductKindSpec:
    if kind.id in KINDS and KINDS[kind.id] is not kind:
        raise ValueError(f"产物种类重复注册: {kind.id}")
    KINDS[kind.id] = kind
    return kind


#: 读「本页每列格数」的步（2026-11-27，朱楓林集序页六行十四字、正文九行二十字）：册配置写了 `chars_per_line_pages`
#: 时，这几步跑点名页期间 `ctx.book.chars_per_line` 换成表里的数（`_cpl_page_view`）。换在注册处、不改各步代码：
#: 步模块的代码指纹不动，没写表的册产物与指纹逐位不变；写了表的册由 `engine._self_payload` 加键 `cpl_pages` 过期。
CPL_PAGES_STEPS = frozenset({"border_detect", "column_geometry", "column_gate", "row_segment",
                             "row_segment_gate", "cut_gate"})


def _cpl_page_view(run_page: Callable) -> Callable:
    """包一层 `run_page`：点名页期间 `ctx.book` 换成 `chars_per_line` 改为本页数的浅拷贝，跑完换回。
    各步自己的 `chars_per_line`／`n_body_slots`／`expected_slots` 参数显式写了的仍优先（与册级 `chars_per_line` 同口径）。"""
    import copy
    import functools

    @functools.wraps(run_page)
    def wrapped(self, ctx, page, *a, **kw):
        book = getattr(ctx, "book", None)
        table = getattr(book, "chars_per_line_pages", None) or {}
        n = table.get(int(page)) if table else None
        if not n or n == book.chars_per_line:
            return run_page(self, ctx, page, *a, **kw)
        view = copy.copy(book)
        view.chars_per_line = int(n)
        ctx.book = view
        try:
            return run_page(self, ctx, page, *a, **kw)
        finally:
            ctx.book = book
    wrapped._cpl_page_view = True  # type: ignore[attr-defined]
    return wrapped


def register_step(cls: type["Step"]) -> type["Step"]:
    if cls.spec.id in CPL_PAGES_STEPS and not getattr(cls.run_page, "_cpl_page_view", False):
        cls.run_page = _cpl_page_view(cls.run_page)  # type: ignore[method-assign]
    if not getattr(cls.run_page, "_page_switch_view", False):
        from .page_switch import page_view      # 页级开关表（core/page_switch.py）：点名页叠参数，不改各步代码
        cls.run_page = page_view(cls.run_page)  # type: ignore[method-assign]
    inst = cls()
    sid = inst.spec.id
    if sid in STEPS and type(STEPS[sid]) is not cls:
        raise ValueError(f"Step 重复注册: {sid}")
    for k in (*inst.spec.consumes, *inst.spec.optional_consumes, *inst.spec.produces):
        if k not in KINDS:
            raise ValueError(f"Step {sid} 引用了未注册的产物种类 {k!r}")
    for k, _f in inst.spec.optional_consumes_when:
        if k not in inst.spec.optional_consumes:
            raise ValueError(f"Step {sid}: optional_consumes_when 的 {k!r} 不在 optional_consumes 里")
    STEPS[sid] = inst
    return cls


def kind_of(kind_id: str) -> ProductKindSpec:
    try:
        return KINDS[kind_id]
    except KeyError:
        raise KeyError(f"未注册的产物种类: {kind_id}") from None


def producer_of(kind_id: str) -> "Step":
    for s in STEPS.values():
        if kind_id in s.spec.produces:
            return s
    raise KeyError(f"没有 Step 产出 {kind_id!r}")


def resolve_step_id(name: str) -> str:
    """人查产物时常把 kind_id 和 step_id 搞混——多数步骤两者同名，
    `context_decide`（step_id）产 `context_decision`（kind_id）这种**不同名**的
    是例外，按名字直查目录（`ProductStore.step_dir` 用 step_id）会悄悄查到
    空目录、0 条，不报错（任务卡 #54 第21条）。

    `name` 既可能是 step_id 也可能是 kind_id：是 step_id 原样返回；
    是 kind_id 就解到产出它的 step_id；两者都不是就报错，报错里列出
    已注册的 kind_id 供对照（截了前 30 个，免得刷屏）。
    """
    from .decide_names import canonical_step      # 收尾步旧名 seed_admit 归到 char_decide（P3a-3）
    name = canonical_step(name)
    if name in STEPS:
        return name
    if name in KINDS:
        return producer_of(name).spec.id
    valid = sorted(KINDS.keys())
    raise KeyError(
        f"{name!r} 既不是已知的 step_id，也不是已知的产物种类(kind_id)。"
        f"已注册的产物种类（前 30 个）: {valid[:30]}"
    )


def attach_gate(step_id: str, gate: GateSpec) -> None:
    """把一道闸挂到某个已注册 Step 的 spec 上——只覆盖这一个实例的 `spec`
    （`dataclasses.replace` 出一份新的、其余字段原样复制），不改该 Step 自己的
    源文件。挂闸的 Step 与被挂的 Step 是两个不同的 `StepSpec.id`：闸自己按它
    的 `id` 正常注册、正常落盘（见 `register_step`），这里只是让引擎知道
    「跑完这个 Step 之后，接着自动跑那道闸」（见 `core.engine.Engine.run`）。

    调用时机：闸模块（`gates/`）在 import 时调用，必须晚于它要挂的 Step 被
    `register_step` 注册——`steps/__init__.py` 末尾 `import ..gates` 保证这个顺序。
    """
    step = STEPS[step_id]
    step.spec = dataclasses.replace(step.spec, gate=gate)



def _with_book_params(p: BaseModel, step: "Step", ctx: "RunContext") -> BaseModel:
    """书 yaml 顶层 `params:` 段（`BookSpec.params`，2026-09-27，D-书级admit覆盖）
    覆盖**这一步**的参数——形状与管线 yaml 的 `params:` 一样 `{step_id: {字段: 值}}`，
    取的是 `ctx.book.params.get(step.spec.id)`。设计初衷：全唐文一直靠命令行
    `--params '{"seed_admit": {"use_context": false}}'` 临时挡住 `context` 通道
    的错放行，漏带一次这个参数这一整轮就白挡——书级 yaml 能把这个决定钉死，
    不必每次跑批都记得带命令行参数。

    **经 Engine 跑时**册配置已在 `Engine.__init__` 里按字典叠在管线 yaml 之上、调用方覆盖之下
    （2026-11-03），这里看到的字段都已「显式」，原样返回。这个函数只对**不经 Engine 直接建的
    RunContext**（控制台、审字卡、报告等）起作用：按「写没写」判断，调用方显式传过的字段不碰。

    `ctx.book.params` 没有这个 Step 的条目、或条目是空字典时原样返回，逐字节
    行为不变——书 yaml 没写 `params:` 这一段的册，加这个函数前后产物指纹相同。
    **必须重新构造**，不能 `model_copy`：跟 `_with_book_corpus` 一样，某些参数类
    在 `model_post_init` 里按字段算派生指纹，只有重新构造才会触发。

    放在 `params_for` 参数链的最前面（先于 `_with_book_corpus` 等四个函数）：
    书 yaml 里显式配的字段是用户的明确决定，应该压过那几个函数算的「按本书
    convenience 默认值」，不能反过来被它们先占了「仍是默认值」这个判据的位置。
    """
    from .pipeline import rehome_params
    book_kv = rehome_params(getattr(ctx.book, "params", None) or {}).get(step.spec.id)
    if not book_kv:
        return p
    # 调用方（CLI `--params`／`--override`／管线 yaml／Engine 已叠好的册配置）显式传过的字段不碰——按「写没写」判，不按「等不等于默认值」判：
    # 否则册 yaml 开了的开关，命令行显式传 false（恰是默认值）会被册 yaml 静默改回去。
    explicit = getattr(p, "model_fields_set", set())
    overrides = {k: v for k, v in book_kv.items() if k not in explicit and v is not None}   # null = 回 Step 默认
    if not overrides:
        return p
    return type(p)(**{**p.model_dump(), **overrides})



# ── 参数链里按步骤模块算的几环（清理 S2，2026-12-04）─────────────────
#: 整理本语料、生僻字模型指纹、证人／补缺本指纹这五环要读步骤模块里的常量与函数（align_ref、context_decide、
#: rare_candidates、clustering.cnn_candidates），实现放在 `steps/params_hooks.py`，由它在 `import open_guji_cv.steps`
#: 时登记进来——core 不反过来 import steps（`tests/guards/test_architecture.py`）。没登记＝steps 包没 import 过，
#: 也就不会有这些步骤的参数对象，原样返回与原来逐字节相同。顺序仍由 `RunContext.params_for` 定。
_STEP_PARAM_HOOKS: dict[str, Callable[[BaseModel, "RunContext"], BaseModel]] = {}


def register_param_hook(name: str, fn: Callable[[BaseModel, "RunContext"], BaseModel]) -> None:
    _STEP_PARAM_HOOKS[name] = fn


def _step_param_hook(name: str) -> Callable[[BaseModel, "RunContext"], BaseModel]:
    def call(p: BaseModel, ctx: "RunContext") -> BaseModel:
        fn = _STEP_PARAM_HOOKS.get(name)
        return fn(p, ctx) if fn is not None else p
    call.__name__ = name
    return call


_with_book_corpus = _step_param_hook("_with_book_corpus")          # steps/align_ref 也从这里取
_with_book_real_proto = _step_param_hook("_with_book_real_proto")
_with_witness_fingerprint = _step_param_hook("_with_witness_fingerprint")
_with_fill_fingerprint = _step_param_hook("_with_fill_fingerprint")
_with_ref2_fingerprint = _step_param_hook("_with_ref2_fingerprint")
_with_book_gw = _step_param_hook("_with_book_gw")


def _with_pua_table_pin(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """册 yaml `pua_table_pin: N` → 码表内容指纹进参数（见 `core/pua_table_pin.py`）。"""
    from .pua_table_pin import with_pua_table_pin
    return with_pua_table_pin(p, ctx.book)


def _with_corpus_pin(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """册 yaml `corpus: N` → 语料类内容指纹换成 `corpus-vN`（见 `core/corpus_pin.py`）。"""
    from .corpus_pin import with_corpus_pin
    return with_corpus_pin(p, ctx.book)


def _with_glyph_pin(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """册 yaml `glyph_pin: N` → 字形库内容指纹换成 `glyph-gN`（见 `core/glyph_pin.py`）。"""
    from .glyph_pin import with_glyph_pin
    return with_glyph_pin(p, ctx.book)


def _with_book_ledger(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`SeedAdmitParams.edition`（本书用字账的键）还是缺省值（殿本的 `wuyingdian_zongmu`）时按这册的书换键
    （2026-11-03，见 `core/ledger_edition.py`）：别的书读自己的账，没有就是空账，不再拿殿本的惯刻形当先验。
    殿本、认不出书的册原样返回，参数与指纹逐字节不变。重新构造，`model_post_init` 按新键重算 `ledger_fingerprint`。"""
    if not (hasattr(p, "edition") and hasattr(p, "ledger_fingerprint")):
        return p
    from .ledger_edition import ZONGMU_EDITION, edition_for
    if p.edition != ZONGMU_EDITION:
        return p                        # 显式写了别的键
    ed = edition_for(ctx.book.id, ZONGMU_EDITION)
    if ed == p.edition:
        return p
    return type(p)(**{**p.model_dump(), "edition": ed, "ledger_fingerprint": ""})


def _with_book_step6_ai(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`ContextDecideParams.ai_evidence` 缺省时按书级配置 `step6_ai:` 填（2026-09-27，
    D-Step6 导回管线）。同 `_with_book_corpus` 一个道理：要在 `params_for` 里填，
    指纹（`params_hash`）与 `run_page` 才拿到同一份；必须**重新构造**以触发
    `model_post_init` 算内容指纹。相对路径锚工作区根（没有工作区则锚 cwd）。
    书没配 `step6_ai`、或调用方显式传了 `ai_evidence` 的，原样返回。"""
    if not hasattr(p, "ai_evidence") or p.ai_evidence:
        return p
    rel = getattr(ctx.book, "step6_ai", "") or ""
    if not rel:
        return p
    from .workspace import workspace_root
    path = Path(rel)
    if not path.is_absolute():
        path = (workspace_root() or Path.cwd()) / path
    return type(p)(**{**p.model_dump(), "ai_evidence": str(path), "ai_evidence_fingerprint": ""})


# ── 运行上下文 ───────────────────────────────────────────────────────
class StaleRenderError(RuntimeError):
    """缓存图要现算，但产出它的那一步这一页产物与现在的册配置／再生结果对不上（`RunContext.materialize`、
    `column_warp.render`）。宁可报错，不悄悄出一张跟产物坐标不符的图（2026-11-25）。"""


def _column_end_inert_keys(ctx: "RunContext", step: "Step", then: dict) -> tuple[str, ...]:
    """`column_end` 的 `outer_gap` 只在剥层 ≥2 时才进 `trim_ends`（`layer_gap` 只给第二道线用）。产物时与现在的剥层
    都 <2（`strip_layers` 写了的边用它、否则跟 `frame_layers`；后汉书只写 `frame_declared`、`frame_layers` 空＝1/1）时，
    给册补写／改 `outer_gap` 不改列图一个像素，别拦（后汉书 2026-12-15：★main 对照包 manifest 记 outer_gap={}，
    册 yaml 补了 outer_gap 后对照侧冷缓存再生被护栏拒，seg check 把 StaleRenderError 当成「没有列图」）。
    `frame_layers` 自己变了仍在 diff 里，照拦。"""
    p = ctx.params_for(step)
    old = p.layers(then.get("frame_layers"))
    new = p.layers(ctx.book.frame_layers)
    return ("outer_gap",) if max(old) < 2 and max(new) < 2 else ()


#: 产出缓存图的步里「哪些 book_deps 字段在当前配置下其实不影响图」（`render_book_drift` 放行）。键＝步 id，
#: 值＝(ctx, step, 产物时 book_deps 取值) → 可忽略的字段名。放在这里而不放步骤类里：不动步骤模块就不动它的代码指纹。
_RENDER_DRIFT_INERT: dict[str, "Callable[[RunContext, Step, dict], tuple[str, ...]]"] = {
    "column_end": _column_end_inert_keys,
}


class RunContext:
    """一次运行里 Step 看到的全部环境。Step 通过它读上游产物、拿原图、走图像缓存。"""

    def __init__(self, book: "BookSpec", store: "ProductStore", cache: "ImageCache",
                 params: dict[str, BaseModel] | None = None,
                 log: Callable[[str], None] | None = None,
                 pipeline=None):
        self.book = book
        self.store = store
        self.cache = cache
        #: 不给 `params`（控制台、`guji cache get／warm`、审阅卡等不经 Engine 直接建的 ctx）：第一次取参数时按
        #: `core/pipeline.resolve_params` 现算，与 Engine 同一份。以前这里是空表，只补得上册配置那层，**套书缺省**
        #: （书仓 `code/defaults.yaml`）整层丢掉：史記 column_warp `tight_rule_band` 没开，再生列图把贴列左缘的
        #: 偏旁当界行抹掉，`cache get` 取到的「約」只剩「勺」，与跑步时出的字块不同（SJ r39 03:177:8:21b，2026-11-11）。
        self._params: dict[str, BaseModel] | None = params
        self.log = log or (lambda s: print(s, flush=True))
        self._raw: "OrderedDict[int, np.ndarray]" = OrderedDict()
        #: 查「谁产出这种产物」按这条管线来（2026-09-14，三模式方案「地基 2」）。
        #: 不传就按册的 edition 选默认管线（`core.pipeline.default_pipeline_id`）——
        #: 控制台 / CLI 那些不经 Engine 直接建 RunContext 的调用点不用改。
        self._pipeline = pipeline
        #: 格级复用开关（`core/reuse.py`）。环境变量 `GUJI_NO_REUSE=1` 关掉——用环境
        #: 变量而不是 Step 参数，是因为参数进指纹，加一个参数会让全书产物过期；
        #: 也不走 Engine 的形参，并行 worker 自己建 ctx、拿不到 Engine。
        import os as _os
        self.reuse_enabled = _os.environ.get("GUJI_NO_REUSE") != "1"
        #: 一步跑批期间的参数缓存 {step_id: 参数}，引擎跑一步时设、跑完清（`Engine._run_one_step`），
        #: 并行 worker 一个进程只跑一步，建 ctx 时就设。None＝不缓存，每次现算（控制台等直接建的 ctx）。
        self._params_memo: dict | None = None
        #: 字块图尺寸核对（`image`／`_patch_shape_stale`）：这个进程里已经整页清过缓存的页（`p0172`），不再核
        self._shape_purged: set[str] = set()

    @property
    def params(self) -> dict[str, BaseModel]:
        if self._params is None:
            from .pipeline import resolve_params
            self._params = resolve_params(self.pipeline, self.book)
        return self._params

    @params.setter
    def params(self, value: dict[str, BaseModel]) -> None:
        self._params = value

    @property
    def pipeline(self):
        if self._pipeline is None:
            from .pipeline import default_pipeline_id, load_pipeline
            self._pipeline = load_pipeline(default_pipeline_id(self.book))
        return self._pipeline

    def producer(self, kind_id: str) -> "Step":
        """本管线里产出 `kind_id` 的 Step；同一种产物有多个产出者时（刻本链 /
        现代链各一个）以当前管线为准，别用全局的 `producer_of`。"""
        return self.pipeline.producer_of(kind_id)

    # 参数
    def params_for(self, step: "Step") -> BaseModel:
        """这一步这次跑用的参数。**指纹与 run_page 必须拿到同一份**，所以「按册换语料」
        这类改写要在这里做，不能留在 `run_page` 里。

        2026-09-21 修：`align_ref` / `context_decide` 的 `corpus` 缺省是四庫總目那份，
        `run_page` 里用 `_with_book_corpus()` 换成本册自己的整理本并重算 `corpus_fingerprint`，
        而 `Engine.fingerprint()` 走的是**没换过的**那份——两边算的不是同一个东西，于是
        这两步**永远判过期，跑多少次都洗不掉**（bxgb 实测：引擎按不存在的
        `zongmu_wenyuange_wikisource.txt` 算出 `a8c79b1a`，run_page 按
        `beixingrilu_jiaoduiben.txt` 算出 `a7729ad3`，产物里记的又是上一轮的
        `4bf07e96`，三个互不相同）。产物内容一直是对的（run_page 用的语料没错），
        坏的只是新鲜度判断——它长期显示过期，让人分不清真该重跑还是假警报。

        凡是 `references` 指向非缺省语料的书都中招；四庫總目因缺省值恰好就是它的语料，
        反而不显——**这类"只在别的书上犯"的错，不跨书验就看不见**。

        2026-09-27 补 `_with_book_real_proto()`：`RareCandidatesParams.model_fingerprint`
        同一个坑（见该函数文档）——`rare_candidates` 的开关/来源转正二。

        2026-09-27 又补 `_with_witness_fingerprint()`：`AlignRefParams.witness_fingerprint`
        同一个坑，`witness_strategy != "legacy"` 时按 `references` 全部文件算（任务书
        D-多证人对齐策略）。
        `_with_book_gw()`（同日，T4 变体形）跟在它后面再叠一层——两个书级开关各自
        对 `RareCandidatesParams.model_fingerprint` 生效，顺序不能换（见 `_with_book_gw`
        文档「基准要带上 real_proto」那段）。

        2026-09-27 再补 `_with_book_params()`（D-书级admit覆盖）：书 yaml 顶层
        `params:` 段按字段通用覆盖任意 Step 的参数（`BookSpec.params`），放在**最前面**
        ——它是用户在书 yaml 里的明确配置，不该被下面几个"按本书 convenience
        默认值"的函数抢先占了"仍是默认值"这个判据的位置（见该函数文档）。
        """
        held = getattr(self, "_page_params", None)
        if held and step.spec.id in held:   # 页级开关表点名的页正在跑（core/page_switch.page_view）
            return held[step.spec.id]
        memo = self._params_memo
        if memo is not None and step.spec.id in memo:
            return memo[step.spec.id]
        p = self.params.get(step.spec.id)
        if p is None:
            p = step.spec.params()
        p = _with_book_params(p, step, self)
        hook = getattr(step, "book_params", None)
        if hook is not None:            # Step 自己按本册补的派生参数（如 row_segment 自动配页的本册指纹）
            p = hook(p, self)
        p = _with_book_corpus(p, self)
        p = _with_book_real_proto(p, self)
        p = _with_witness_fingerprint(p, self)
        p = _with_fill_fingerprint(p, self)
        p = _with_ref2_fingerprint(p, self)   # 备用参校本重锚（CV4 12-24）：册里有备用参校本才非空
        p = _with_book_gw(p, self)
        p = _with_book_step6_ai(p, self)
        p = _with_book_ledger(p, self)  # 用字账按书选（缺省键是殿本的账）
        p = _with_glyph_pin(p, self)    # 册钉了字形库：人裁、近似字指纹换成钉号
        p = _with_pua_table_pin(p, self)  # 册钉了 PUA 码表共享层版本：码表内容指纹进参数
        p = _with_corpus_pin(p, self)   # 必须最后：册钉了语料库版本，内容指纹整体换成版本号
        if memo is not None:
            memo[step.spec.id] = p
        return p

    #: `_raw` 最多留几页（见 `raw_page`）。引擎按 step-major 顺序跑——
    #: 一个 Step 对全书每一页依次调用一次，同一个 `RunContext`／`self._raw`
    #: 贯穿整本书——**不是**只处理当前页那一刻才存在。留 2 页给相邻页偶尔
    #: 互相借用的场景（目前没有这种调用，纯防御）。
    _RAW_MAX = 2

    # 原图（灰度 uint8）。同一页只读一次。
    def raw_page(self, page: int) -> np.ndarray:
        """读序空间的「原图」。

        **横排书在这里顺时针旋转 90°**（三模式方案 §三）：转完之后原图第一行
        变成最右列、行内第一个字变成最上格，恰好落进竖排的规范空间
        `raw_page_px@top-right`，于是 Step1–4 那几百行按「列竖直」写的几何代码
        一行不用改。管线其余部分看到的永远是「竖排」。

        代价记在这里，别让后人找：**产物坐标从此是读序空间，不是原图坐标**。
        面向人的三处（控制台叠图、金标锚点、Step9 导出）要转回去，走
        `core/anchor.py` 的 `to_original()`；那部分尚未实现，所以横排书现在
        跑得了算法、叠图看着是横躺的。

        ⚠️ **`_raw` 必须有界**（2026-09-27，R-rare-mem 急件）：这里此前是无界
        `dict`，注释写着「同一页只读一次」，实现却是「每一页都留一份，一本书
        跑到底」——引擎按 step-major 顺序跑（一个 Step 对全书每页各调一次），
        188 页 × 每页原图 ~7MB，实测一遍 `border_detect`（`raw_page` 的调用方
        之一）跑下来 `_raw` 自己就攒到 1.4GB，且这份状态跨步骤持续存在
        （border_detect 那一遍攒的页，column_warp/rare_candidates 那几遍也不
        会释放，同一个 `RunContext` 全程共用）。四庫 vol03 服务器上
        `rare_candidates` 单进程涨破 3G 被杀，这是主要分量之一：轮到
        `rare_candidates` 跑时，`_raw` 早已被它前面那几个读原图的 Step
        （border_detect / column_warp / line_detect）攒满了整本书。改成 LRU
        （`_RAW_MAX` 页），没有任何调用点会跨页借用原图（`grep -rn "raw_page("`
        实测全部传的是 `run_page` 自己收到的那个 `page` 参数），所以留 2 页
        纯防御、行为不变；实测同样跑一遍 `border_detect` 全书，RSS 从
        72MB→1410MB（改前）变成 72MB→146MB 就不再涨（改后）。
        """
        ink = getattr(self.book, "ink", None)
        if ink is not None:
            # 墨层与原样亮度两种图共用这个 LRU，键带上是哪种（同一 ctx 跨步复用，见 `LUMA_STEPS`）
            key = (page, self.step_id in self.LUMA_STEPS)
            if key in self._raw:
                self._raw.move_to_end(key)
                return self._raw[key]
            img = self._ink_page(page, ink)
            self._raw[key] = img
            while len(self._raw) > self._RAW_MAX:
                self._raw.popitem(last=False)
            return img
        if page in self._raw:
            self._raw.move_to_end(page)
            return self._raw[page]
        path = self._page_path(page)
        img = imread(str(path), 0) if path.exists() else None
        if img is None:
            raise FileNotFoundError(f"原图缺失或读不出来: {path}")
        if img.ndim == 3:
            import cv2
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if getattr(self.book, "writing_mode", "vertical-rl") == "horizontal-tb":
            img = np.rot90(img, -1).copy()   # -1 = 顺时针；copy 保证内存连续
        fb = getattr(self.book, "faint_binarize", ())
        if fb and page in fb:
            # 点名页（册 `faint_binarize`）淡墨灰度页读图时转黑白（utils/faint_ink；放在旋转之后，只换读进来的图）
            from ..utils.faint_ink import binarize_faint
            img = binarize_faint(img, int(getattr(self.book, "faint_binarize_thr", 185)))
        if getattr(self.book, "binarized_input", False):
            # 整页二值副本（`book.binarized_input`）。放在旋转**之后**：
            # Sauvola 的窗口是各向同性的，先转后转结果一样，但纸缘护栏
            # 按的是「转完之后」的四条边，与下游几何看到的边一致。
            from ..utils.binarized import binarize_page
            img = binarize_page(img)
        self._raw[page] = img
        while len(self._raw) > self._RAW_MAX:
            self._raw.popitem(last=False)
        return self._raw[page]

    #: 写了 `ink` 的册上，这几步读**原样亮度图**（不做墨层转换、不二值）：
    #: 印章是朱色的，墨层 `max`／`red` 正好把它压没，认印就得看原样；反色带检测是 Step0 体检，也看原样。
    #: 由引擎跑步时设的 `step_id` 判（`Engine._run_one_step`、并行 worker）；没设（控制台等）一律给墨层。
    LUMA_STEPS = frozenset({"seal_detect", "invert_detect"})
    #: 当前在跑哪一步（引擎设，见上）
    step_id: str | None = None

    def luma_page(self, page: int) -> np.ndarray:
        """原样亮度整页（灰度）：写了 `book.ink` 的册上 `raw_page` 给墨层二值图（细浅线成虚线），要看浅灰细线的步骤（2e `frame_detect`）读这个；
        没写 `ink` 的册就是 `raw_page`。与 `raw_page` 共用 LRU（键带「亮度」标记）。"""
        ink = getattr(self.book, "ink", None)
        if ink is None:
            return self.raw_page(page)
        key = (page, True)
        if key in self._raw:
            self._raw.move_to_end(key)
            return self._raw[key]
        img = self._ink_page(page, ink, luma=True)
        self._raw[key] = img
        while len(self._raw) > self._RAW_MAX:
            self._raw.popitem(last=False)
        return img

    def _ink_page(self, page: int, ink, luma: bool | None = None) -> np.ndarray:
        """`book.ink` 写了时的 `raw_page`：彩色读入 → 墨层（＋二值）；`LUMA_STEPS` 给原样亮度。
        与 `utils.binarized.build_binarized` 共用 `utils.ink.ink_page`，几何看的、二值副本、人审看的是同一张。"""
        import cv2
        from ..utils.ink import ink_page
        path = self._page_path(page)
        img = imread(str(path), cv2.IMREAD_COLOR) if path.exists() else None
        if img is None:
            raise FileNotFoundError(f"原图缺失或读不出来: {path}")
        if (self.step_id in self.LUMA_STEPS) if luma is None else luma:
            out = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            out = ink_page(img, ink)
        if getattr(self.book, "writing_mode", "vertical-rl") == "horizontal-tb":
            out = np.rot90(out, -1).copy()
        return out

    def _page_path(self, page: int) -> "Path":
        """这一页从哪读：登记过预清理且产物已生成的，读修好的那张；否则读原图。

        逻辑见 `utils.preclean.effective_raw_path`——叠图（`render.overlay`）
        与这里必须共用同一份判断，不能各写一遍。
        """
        from ..utils.preclean import effective_raw_path
        return effective_raw_path(self.book, page, log=self.log)

    def raw_size(self, page: int) -> tuple[int, int]:
        h, w = self.raw_page(page).shape[:2]
        return w, h

    # 上游数值产物
    def _table_chars_on(self) -> bool:
        """本管线里有表格页适配器（`table_chars` 步）吗。没有（所有缺省管线）＝下面两处读口一律不动，产物与行为逐字节不变。"""
        return self.pipeline.provides("table_char_index")

    def product(self, kind_id: str, page: int) -> Any:
        if kind_id == "char_index" and self._table_chars_on():
            return self._merged_char_index(page)
        return self._product(kind_id, page)

    def _merged_char_index(self, page: int) -> Any:
        """`char_index`（cell_shrink，正文列）并上 `table_char_index`（表格页适配器，合成列≥1000000）。统一读口：
        下游各步照旧 `ctx.product("char_index", page)`。表格产物缺席或空表＝原样返回正文那份（同一个对象）；
        没有正文列（整页表）＝只返回表格那份；半文半表＝两边列合并，并写 `col_x`（正文列右沿 x_tr，取字框最小 x0）
        与表带的 `strip_x`，下游按 `clustering.col_order` 排读序。"""
        try:
            body = self._product("char_index", page)
        except FileNotFoundError:
            body = None
        try:
            tab = self._product("table_char_index", page)
        except FileNotFoundError:
            tab = None
        if tab is None or not tab.columns:
            if body is None:
                raise FileNotFoundError(f"上游产物缺失: char_index {page_key(page)}（先跑 cell_shrink）")
            return body
        if body is None or not body.columns:
            return tab
        col_x = {str(c.col): min(r.bbox_page[0] for r in c.chars if r.bbox_page) for c in body.columns
                 if any(r.bbox_page for r in c.chars)}
        return body.model_copy(update={"columns": [*body.columns, *tab.columns], "col_x": col_x,
                                       "strip_x": dict(tab.strip_x),
                                       "table_src": tab.table_src})

    def _product(self, kind_id: str, page: int) -> Any:
        step = self.producer(kind_id)
        obj = self.store.read(self.book.id, step.spec.id, page_key(page), kind_id)
        if obj is None:
            raise FileNotFoundError(f"上游产物缺失: {kind_id} {page_key(page)}（先跑 {step.spec.id}）")
        return obj

    def has_product(self, kind_id: str, page: int) -> bool:
        # 这条管线里根本没有生产者的可选上游（如 modern_body 的 seals）一律当缺席，
        # 不去读全局生产者目录里也许残留的旧产物（`Pipeline.provides`）
        if self._pipeline is not None and not self._pipeline.provides(kind_id):
            return False
        step = self.producer(kind_id)
        return self.store.exists(self.book.id, step.spec.id, page_key(page))

    # 派生图像：查缓存，没有就让产出它的 Step 现算
    def cache_stamp(self, kind_id: str, key: str) -> str | None:
        """这张缓存图该对着的产物版本：产出它的那一步、这一页产物的 sha（见 `products/cache.py` 页戳）。
        那一页还没有 ok 的产物 → None（不验）。"""
        import re as _re
        m = _re.match(r"^p\d{4}", key)
        if not m:
            return None
        try:
            ent = self.store.manifest(self.book.id, self.producer(kind_id).spec.id).get(m.group(0))
        except Exception:                      # noqa: BLE001 —— 戳只是护栏，取不到不挡出图
            return None
        if ent is None or ent.status != "ok" or not ent.sha256:
            return None
        return image_stamp(ent.sha256, ent.images, kind_id)

    def render_book_drift(self, step: "Step", key: str) -> dict | None:
        """现算图之前的护栏（2026-11-25，CV4→CV0 殿本 frame_layers）：产出它的那一步这一页产物是按哪份
        `book_deps` 跑的（manifest `book`），与现在册配置的取值比。不同 → {字段: (产物时, 现在)}；
        相同、没 book_deps、没记录（老条目／还没产物）→ None（不验）。

        `render` 读的是**现在**的册配置，产物（窗口、warped_size、格坐标）却是**当时**的配置出的：改了 yaml
        而还没重跑这一步时冷缓存再生出的图跟产物对不上，下游按旧坐标裁新图就裁偏，而且一切状态都显示正常。
        指纹里早有 book_deps（产物会报过期），但只跑下游、上游没重跑时没人拦——这里拦。"""
        if not step.spec.book_deps:
            return None
        import json as _json
        import re as _re
        m = _re.match(r"^p\d{4}", key)
        if not m:
            return None
        try:
            ent = self.store.manifest(self.book.id, step.spec.id).get(m.group(0))
        except Exception:                      # noqa: BLE001 —— 取不到记录不挡出图（同 cache_stamp）
            return None
        if ent is None or ent.status != "ok" or ent.book is None:
            return None
        from .engine import book_dep_values
        now = _json.loads(_json.dumps(book_dep_values(step, self.book), sort_keys=True))
        then = _json.loads(_json.dumps(ent.book, sort_keys=True))
        diff = {k: (then.get(k), now.get(k)) for k in sorted(set(now) | set(then)) if then.get(k) != now.get(k)}
        inert = _RENDER_DRIFT_INERT.get(step.spec.id)
        if diff and inert is not None:
            try:
                skip = inert(self, step, then)
            except Exception:                  # noqa: BLE001 —— 判不了就按漂移拦（保守）
                skip = ()
            diff = {k: v for k, v in diff.items() if k not in skip}
        return diff or None

    def chain_fingerprint(self, step_id: str, page: int) -> str | None:
        """`step_id` 及它在本管线里的全部上游这一页 manifest 指纹的合哈希（16 位）：跨机器共享派生图的键
        （2026-11-25「字块随包存 R2」）。每步指纹含自身版本、参数、代码、册配置与直接上游产物 sha，最上游吃原图 sha，
        任何一项变了它就变。只读 manifest、不重算；哪一步这一页没有 ok 记录回 None（不取不传）。"""
        import hashlib
        pl = self.pipeline
        if step_id not in pl.steps:
            return None
        seen: list[str] = []
        stack = [step_id]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.append(cur)
            stack.extend(pl.upstream(cur))
        parts = []
        pk = page_key(page)
        for sid in sorted(seen):
            try:
                ent = self.store.manifest(self.book.id, sid).get(pk)
            except Exception:                  # noqa: BLE001
                return None
            if ent is None or ent.status != "ok" or not ent.fingerprint:
                return None
            parts.append(f"{sid}:{ent.fingerprint}" + "".join(f":{k}={v}" for k, v in sorted((ent.images or {}).items())))
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]

    def _page_fetch(self, kind_id: str, key: str, stamp: str | None) -> None:
        """缓存不在时整页去别处取一次（`core.derived.PAGE_FETCHER`）。同一进程同一页只试一次。"""
        import re as _re
        from . import derived
        m = _re.match(r"^p(\d{4})", key)
        if not m or kind_id not in derived.PAGE_KINDS or not derived.page_fetch_enabled():
            return
        page = int(m.group(1))
        prod = self.producer(kind_id).spec.id
        if getattr(self, "step_id", None) == prod:
            return                         # 产出它的那一步自己在跑：manifest 还是旧的，取回的会是上一代
        tried = self.__dict__.setdefault("_page_fetch_tried", set())
        if (kind_id, page) in tried:
            return
        tried.add((kind_id, page))
        if self.cache.get(self.book.id, kind_id, key, stamp=stamp) is not None:
            return
        fp = self.chain_fingerprint(prod, page)
        if not fp:
            return
        try:
            derived.PAGE_FETCHER(self.book.id, kind_id, page, fp, self.cache, stamp)
        except Exception as e:                 # noqa: BLE001 —— 取不到就现算
            self.log(f"  （{kind_id} p{page:04d} 没取回：{type(e).__name__}: {str(e)[:120]}，现算）")

    def materialize(self, kind_id: str, key: str) -> Path:
        if kind_id == "char_patch" and _is_table_key(key) and self._table_chars_on():
            kind_id = "table_char_patch"          # 表格字块（列≥1000000）由 table_chars 产、缓存在自己的目录
        step = self.producer(kind_id)
        self._page_fetch(kind_id, key, self.cache_stamp(kind_id, key))

        def build() -> np.ndarray:
            drift = self.render_book_drift(step, key)
            if drift:
                raise StaleRenderError(
                    f"{kind_id} {key} 现算不了：{step.spec.id} 这一页的产物是按旧册配置跑的（"
                    + "；".join(f"{k} {a!r}→{b!r}" for k, (a, b) in drift.items())
                    + f"），按现配置再生的图会和产物坐标对不上。先从 {step.spec.id} 起重跑这一页（或撤回配置改动）。")
            return step.render(self, kind_id, key)

        return self.cache.materialize(
            self.book.id, kind_id, key, build,
            stamp=self.cache_stamp(kind_id, key))

    def image(self, kind_id: str, key: str) -> np.ndarray:
        """读派生图像（缓存没有就现算）。读不出来一律抛错（`strict`），不返回 None——
        调用方拿到的要么是图、要么是异常，没有第三种（overview#407）。"""
        path = self.materialize(kind_id, key)
        try:
            img = imread(str(path), 0, strict=True)
        except OSError as e:
            raise FileNotFoundError(f"缓存图像读不出来: {kind_id} {key}（{path}）: {e}") from e
        if kind_id == "char_patch" and self._patch_shape_stale(key, img):
            # 字块图与现行 char_index 的框尺寸对不上：缓存里混进了别的切分写的图（页戳只比整页一个值；两个产物目录共用一个缓存、
            # 或写图与写戳之间被读，图和戳会错配，戳对得上图却不是这版产物切的——纳兰词 172:6 的疑似成因，2026-12-25）。
            # 整页清掉、按现产物重生；这页本进程只清一次（重生的图就是按现产物切的，尺寸仍不符多半是特殊格，不再循环）。
            page = key[:5]
            import os as _os
            msg = (f"字块图 册 {self.book.id} {key} 尺寸与 char_index 框不符：缓存里 {page} 的字块不是按这版产物切的（别的切分写的图，页戳对得上也没用）")
            if _os.environ.get("GUJI_PATCH_SHAPE", "").lower() == "error":      # 缺省关：警告＋重生，不停下
                raise StaleRenderError(msg + "；GUJI_PATCH_SHAPE=error，停下。清缓存（guji cache clear）后重跑这一页")
            self.cache.invalidate(self.book.id, kind_id, key_prefix=page)
            self._shape_purged.add(page)
            self.log(f"  ⚠️ {msg}：整页清掉按现产物重生。（重生用的是现在缓存里的上游列图；列图本身脏了，字块尺寸仍等于框，这道核对看不出）")
            path = self.materialize(kind_id, key)
            try:
                img = imread(str(path), 0, strict=True)
            except OSError as e:
                raise FileNotFoundError(f"缓存图像读不出来: {kind_id} {key}（{path}）: {e}") from e
        return img

    #: 字块图与框尺寸「对不上」的门槛：高度差 > max(3 像素, 框高的 15%)（宽度不比，见 _patch_shape_stale）。真字块逐格差 ≤ 1.5 像素（纳兰词全册 24,079 张 0 例超 2），
    #: 换了切分的旧图框高常差几十像素。
    _SHAPE_TOL_ABS, _SHAPE_TOL_REL = 3.0, 0.15

    def _patch_shape_stale(self, key: str, img: np.ndarray) -> bool:
        """这张缓存字块图是不是别的切分写的：与现行 char_index 里同键格的框（bbox_col）尺寸比。只比主切的普通格（备选列、表格页、夹注／并格等
        找不到同键的不比）；产出它的 cell_shrink 正在跑、或这页本进程清过一次，不比。读不到 char_index 当没有。"""
        import re as _re
        m = _re.match(r"^p(\d{4})c(\d+)s(\d+)$", key)
        if not m or is_table_col(int(m.group(2))) or key[:5] in self._shape_purged:
            return False
        if getattr(self, "step_id", None) == self.producer("char_patch").spec.id:
            return False
        page = int(m.group(1))
        try:
            dims = self._patch_dims(page)
        except Exception:                      # noqa: BLE001 —— 只是护栏，读不到就不比
            return False
        want = dims.get(key)
        if want is None or img is None or getattr(img, "ndim", 0) < 2:
            return False
        h, w, ph, pw = want
        tol = lambda n: max(self._SHAPE_TOL_ABS, self._SHAPE_TOL_REL * n)       # noqa: E731
        # 只看高度：字块宽度常比框宽（按列宽裁、带邻列边缘）或比框窄（贴列图边），框也可能在另一个尺度里（bbox_col 与字块不同尺度的书）。
        # 高度也对不上、且对页坐标框（bbox_page）也对不上，才算不是按这版产物切的。R2 字块包 520 万张里量过：只比高度、并认页坐标框后，全唐文等书的宽度差与夹注格不再误报，只剩列末截断个位数。
        if abs(img.shape[0] - h) <= tol(h):
            return False
        return not (ph and abs(img.shape[0] - ph) <= tol(ph))

    def _patch_dims(self, page: int) -> dict[str, tuple[float, float, float, float]]:
        """{字块键: (框高, 框宽, 页坐标框高, 页坐标框宽)}（现行 char_index 主切各列；页坐标框没有记 0）。按这一页产物的页戳记忆，产物换了就重取。"""
        stamp = self.cache_stamp("char_patch", f"p{page:04d}c01s1")
        memo = self.__dict__.setdefault("_patch_dims_memo", {})
        hit = memo.get((self.book.id, page))
        if hit is not None and hit[0] == stamp and stamp is not None:
            return hit[1]
        ci = self.product("char_index", page)
        out: dict[str, tuple[float, float, float, float]] = {}
        for col in getattr(ci, "columns", None) or []:
            for c in getattr(col, "chars", None) or []:
                k, b = getattr(c, "patch_key", None), getattr(c, "bbox_col", None)
                if k and b:
                    hh, ww = float(b[3]) - float(b[1]), float(b[2]) - float(b[0])
                    if hh > 0 and ww > 0:              # 退化框（全 0 的占位值）不当尺寸比
                        bp = getattr(c, "bbox_page", None)
                        ph, pw = (float(bp[3]) - float(bp[1]), float(bp[2]) - float(bp[0])) if bp else (0.0, 0.0)
                        out[k] = (hh, ww, ph, pw)
        while len(memo) >= 64:
            memo.pop(next(iter(memo)))
        memo[(self.book.id, page)] = (stamp, out)
        return out


def image_stamp(sha: str, images: dict[str, str] | None, kind_id: str) -> str:
    """缓存图的页戳：产物 sha；记了图摘要的再带上（数值没变、图变了时，别的机器上的旧缓存也会被认出来）。"""
    dg = (images or {}).get(kind_id)
    return f"{sha}+{dg}" if dg else sha


def _is_table_key(key: str) -> bool:
    """字块键 p0012c1020301s4：表格页合成列（`core.table_cols`）。"""
    import re as _re
    m = _re.match(r"^p\d{4}c(\d+)s", key)
    return bool(m) and is_table_col(int(m.group(1)))


# ── Step 基类 ─────────────────────────────────────────────────────────
class Step(ABC):
    spec: StepSpec

    @abstractmethod
    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        """处理一页，返回 {numeric 产物种类 id: schema 实例}。
        图像类产物在这里顺手 `ctx.cache.put(...)`，并实现 `render` 以便缓存丢失时再生。"""

    def render(self, ctx: RunContext, kind_id: str, key: str) -> np.ndarray:
        raise NotImplementedError(f"{self.spec.id} 不会再生 {kind_id}")

    def describe(self) -> dict:
        s = self.spec
        d = {
            "id": s.id, "title": s.title, "version": s.version, "unit": s.unit,
            "consumes": list(s.consumes), "optional_consumes": list(s.optional_consumes),
            "produces": list(s.produces),
            "params": s.params.model_json_schema(), "when": s.when,
        }
        if s.gate:
            d["gate"] = {
                "id": s.gate.id, "unit": s.gate.unit, "on_fail": s.gate.on_fail,
                "levels": [{"id": lv.id, "unit": lv.unit, "desc": lv.desc}
                           for lv in s.gate.levels],
            }
        return d
