"""`RunContext.params_for` 参数链里要读步骤模块的五环（清理 S2，2026-12-04 从 `core/step.py` 原样搬来）。

import `open_guji_cv.steps` 时登记进 `core.step`（`register_param_hook`），core 不再反向 import steps。
函数体与搬家前逐字相同；顺序仍由 `params_for` 定。本模块不在任何 Step 的 `code_deps` 里（原来的 `core/step.py` 也不在）。
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from ..core.step import register_param_hook

if TYPE_CHECKING:
    from ..core.step import RunContext

def _with_book_corpus(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """参数里的整理本语料没显式指定时，换成**这册书自己的**（`references[0].file`）。

    只对带 `corpus` 字段的参数类生效（`align_ref` / `context_decide`），别的步原样返回。
    显式传了 `--params corpus=…` 的照用不误——只在「用的还是缺省值」时替换。

    ⚠️ 必须**重新构造**，不能 `model_copy`：`corpus_fingerprint` 是在 `model_post_init`
    里填的，而 `model_copy` 不触发它——那样换了语料指纹却还是旧的，产物不会 stale，
    等于换语料不生效。

    2026-09-21 从 `steps/align_ref.py` 搬到这里：原先它只在 `run_page` 里调，
    `Engine.fingerprint()` 拿到的是没换过的参数，两边算出不同的指纹（见 `params_for`）。
    """
    if not hasattr(p, "corpus"):
        return p
    from .align_ref import DEFAULT_CORPUS, book_corpus
    if p.corpus != DEFAULT_CORPUS:
        return p
    want = book_corpus(ctx.book.id)
    if want == p.corpus:
        return p
    return type(p)(**{**p.model_dump(), "corpus": want, "corpus_fingerprint": ""})


def _with_book_real_proto(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`RareCandidatesParams.model_fingerprint` 换成**按这册书**算的那份（5-b 转正二，
    2026-09-27）。只对 `RareCandidatesParams` 生效，别的参数类原样返回，跟
    `_with_book_corpus` 同一个坑、同一个补法。

    `model_post_init` 造实例时没有 `ctx.book`，只能填模块级默认（`REAL_PROTO_ENABLED`
    缺省关那份）；此前只靠 `StepSpec.book_deps=("font",)` 兜底整本 `font` 字典的文本
    （yaml 改了会让 self_hash 变，但 `params_hash` 里那格仍是常量，与产物体
    `PageRare.model_fingerprint` 实际用的值对不上）。这里在 `params_for` 里用
    `book_real_proto(ctx.book.font)` 重算，让 `params_hash` 与 `run_page` 算的
    是同一份——顺带补上 `book_deps` 没兜住的那格：`real_proto_fingerprint` 本来就是
    内容指纹（`instances/*.jsonl` 的名字:大小:mtime），`glyph_store` 长内容而 yaml
    文本不动时，这里重算也会跟着变，不必再等 `book_deps`。

    ⚠️ 必须**重新构造**，不能 `model_copy`：同 `_with_book_corpus` 的道理——
    `model_post_init` 只在字段为空串时才填，`model_copy` 不会重新触发这段判断。

    只在「当前值仍是构造时的模块级默认」时才换——跟 `_with_book_corpus` 用
    `p.corpus != DEFAULT_CORPUS` 判断「已经不是缺省值」是同一个道理，这里换成比
    对不带 `ctx.book` 时 `model_post_init` 会填的那份，显式传了 `model_fingerprint`
    的（`GlyphMatchParams.db_fingerprint` 那条注释说的「按某个历史指纹重放」）
    才不会被这里覆盖。`ctx.book` 没有 `font` 属性（旧结构 / 测试用的壳对象）按
    `None` 处理，等价于关。
    """
    from .rare_candidates import RareCandidatesParams
    if not isinstance(p, RareCandidatesParams):
        return p

    def _fp(real_proto) -> str:
        fp = full_fingerprint(real_proto=real_proto)
        if p.struct_probe:
            import hashlib
            pp = Path(p.struct_probe)
            fp += ":probe=" + (hashlib.sha1(pp.read_bytes()).hexdigest()[:12] if pp.exists() else "missing")
        return fp

    from ..clustering.cnn_candidates import book_real_proto, full_fingerprint
    if p.model_fingerprint != _fp(None):
        return p  # 显式传值，或已经按某本书算过（幂等，见下）
    fp = _fp(book_real_proto(getattr(ctx.book, "font", None)))
    if fp == p.model_fingerprint:
        return p
    return type(p)(**{**p.model_dump(), "model_fingerprint": fp})


def _with_witness_fingerprint(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`AlignRefParams.witness_fingerprint` 按**这册书的 `references` 文件**算
    （2026-09-27，任务书-D-多证人对齐策略）。只对 `witness_strategy != "legacy"`
    生效——legacy 策略只用单一 `corpus`，继续吃 `_with_book_corpus` 那份指纹，
    不需要这里再算一遍。

    同 `_with_book_corpus`／`_with_book_real_proto` 一个坑：`model_post_init`
    造实例时没有 `ctx.book`，只能留空；这里在 `params_for` 里补，让
    `Engine.fingerprint()` 与 `run_page` 拿到同一份。只在字段仍是空串（未算过）
    时才填，显式传值的不动。
    """
    # seed_admit 的待审补放 R1/R4（overview#433）也逐格读全部证人：同一份指纹，填进它自己的字段
    lane = (hasattr(p, "lane_witness_fingerprint") and not getattr(p, "lane_witness_fingerprint")
            and (getattr(p, "lane_witness3", False) or getattr(p, "lane_coord", False)))
    if not lane:
        if not hasattr(p, "witness_strategy") or not hasattr(p, "witness_fingerprint"):
            return p
        if getattr(p, "witness_strategy") == "legacy" or getattr(p, "witness_fingerprint"):
            return p
    from ..core.workspace import corpus_path
    from .align_ref import book_corpus
    from .context_decide import corpus_fingerprint
    from ..utils.ref_script import reference_path
    refs = getattr(ctx.book, "references", None) or []
    files = [str(reference_path(r)) for r in refs if r.get("file")]
    if not files:
        files = [str(book_corpus(ctx.book.id))]
    fp = corpus_fingerprint(files)
    return type(p)(**{**p.model_dump(), ("lane_witness_fingerprint" if lane else "witness_fingerprint"): fp})


def _with_fill_fingerprint(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`AlignRefParams.fill_fingerprint` 按册配置里 `use: fill` 的补缺本文件算（GUJI-778，2026-11-30）。
    没有补缺本的册保持空串（不进参数 dump、指纹不变）；显式传了值的不动。"""
    if not hasattr(p, "fill_fingerprint") or getattr(p, "fill_fingerprint"):
        return p
    from .align_ref import fill_refs
    files = [f for _, f in fill_refs(ctx.book)]
    if not files:
        return p
    from ..core.workspace import corpus_path
    from .context_decide import corpus_fingerprint
    from ..utils.ref_script import reference_path
    fp = corpus_fingerprint([str(reference_path(n)) for n in files])
    return type(p)(**{**p.model_dump(), "fill_fingerprint": fp})


def _with_ref2_fingerprint(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`AlignRefParams.ref2_fingerprint` 按册配置里备用参校本（`references[1:]` 非 `use: fill`）的文件算（CV4 2026-12-24）。
    没有备用参校本的册保持空串（不进参数 dump、指纹不变）；显式传了值的不动。"""
    if not hasattr(p, "ref2_fingerprint") or getattr(p, "ref2_fingerprint"):
        return p
    from .align_ref import alt_refs
    refs = [r for _, r in alt_refs(ctx.book)]
    if not refs:
        return p
    from .context_decide import corpus_fingerprint
    from ..utils.ref_script import reference_path
    fp = corpus_fingerprint([str(reference_path(r)) for r in refs])
    return type(p)(**{**p.model_dump(), "ref2_fingerprint": fp})


def _with_book_gw(p: BaseModel, ctx: "RunContext") -> BaseModel:
    """`RareCandidatesParams.model_fingerprint` 再叠一层书级开关：`font.gw_variant.enabled`
    （T4 变体形模板，2026-09-27）。跟在 `_with_book_real_proto` 之后跑，`params_for` 里
    两个开关依次生效——与它同一个坑、同一个补法（`model_post_init` 造实例时没有
    `ctx.book`，只能填模块级默认 `GW_ENABLED` 缺省关那份）。

    这里的「构造时默认值」基准**必须带上 `_with_book_real_proto` 已经生效的
    `real_proto`**，不能直接对 `full_fingerprint()`（两个开关都不传，即两个都按
    模块级）比——那样若某本书只开了 `real_proto` 没开 `gw_variant`，
    `p.model_fingerprint` 在这一步一进来就已经不等于「两者皆模块级」那份，会被
    误判成「显式传值/已经算过」而跳过，`gw_variant` 那半开关就失效了。
    做法：重算一次同一份 `real_proto`（纯读 yaml，无 IO 开销），拿它当基准的固定项，
    只比较 gw 那一维「是否还是构造时的模块级默认」。

    ⚠️ 同样必须**重新构造**，不能 `model_copy`（理由同 `_with_book_real_proto`）。
    """
    from .rare_candidates import RareCandidatesParams
    if not isinstance(p, RareCandidatesParams):
        return p

    from ..clustering.cnn_candidates import book_gw_variant, book_real_proto, full_fingerprint
    font = getattr(ctx.book, "font", None)
    real_proto = book_real_proto(font)

    def _fp(gw_enabled) -> str:
        fp = full_fingerprint(real_proto=real_proto, gw_enabled=gw_enabled)
        if p.struct_probe:
            import hashlib
            pp = Path(p.struct_probe)
            fp += ":probe=" + (hashlib.sha1(pp.read_bytes()).hexdigest()[:12] if pp.exists() else "missing")
        return fp

    if p.model_fingerprint != _fp(None):
        return p  # 显式传值，或已经按某本书算过（幂等，见下）
    fp = _fp(book_gw_variant(font))
    if fp == p.model_fingerprint:
        return p
    return type(p)(**{**p.model_dump(), "model_fingerprint": fp})



for _f in (_with_book_corpus, _with_book_real_proto, _with_witness_fingerprint, _with_fill_fingerprint, _with_ref2_fingerprint, _with_book_gw):
    register_param_hook(_f.__name__, _f)
