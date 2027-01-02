"""引擎：指纹、stale 判定、执行。

指纹 = sha256(step.version, params, 代码哈希, 上游产物 sha)。
上游一改 → 指纹变 → 本步该页 stale；引擎只**标**，不自动重跑（重跑是人下的命令）。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import hashlib
import importlib
import inspect
import json
import multiprocessing
import os
import re
import sys
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pydantic import BaseModel

from . import image_sha, perf as _perf, stale_hooks
from .book import BookSpec
from .pipeline import Pipeline, _produces, resolve_params
from .parallel import effective_jobs, is_parallel_safe, warm_first, worker_threads
from .spec import gated_optional_on, live_optional_consumes, page_key
from .step import CPL_PAGES_STEPS as _CPL_PAGES_STEPS, STEPS, RunContext, Step, image_stamp, kind_of
from ..products.cache import ImageCache
from ..products.manifest import ManifestEntry
from ..products.store import ProductStore
from ..utils.preclean import effective_raw_path

FRESH, STALE, MISSING, FAILED, BLOCKED = "fresh", "stale", "missing", "failed", "blocked"

_code_hash_cache: dict[str, str] = {}


def _module_source_hash(mod_name: str) -> str:
    """模块源码的哈希，**只认代码**（2026-10-06，overview#413 用户定）：去掉注释和 docstring、
    行尾归一（CRLF→LF）、去空行和行尾空白之后再算。

    沿革：最早直接哈希文件字节；2026-09-20 改成行尾归一——实锤过编辑器把 CRLF 存回 LF，
    内容一字未改，Step2 闸以下 11 步 54 页全线过期。2026-10-06 再进一步：改注释、补 docstring
    也会让各书产物整体过期，逼得大家不敢整理代码，所以注释和 docstring 也不进指纹。
    改代码本身（哪怕只改一个常量）照样判过期。见 `code_only_text`。
    2026-10-20 起例外一条：在 `core/code_equiv.py` 登记过「产物逐字节不变」的改动，返回改前的哈希。
    """
    if mod_name in _code_hash_cache:
        return _code_hash_cache[mod_name]
    # 产物逐字节不变的提速改动登记过等价的，换回旧哈希（core/code_equiv.py）
    from .code_equiv import canonical
    h = canonical(mod_name, _module_raw_hash(mod_name))
    if mod_name.startswith("guji_book."):
        from .book_code import load
        bc = load()
        if bc is not None:
            m = {new: old for mod, new, old in bc.entries if mod == mod_name}
            seen = set()
            while h in m and h not in seen:      # 书仓 code/equiv.yaml 的等价登记，链式同 code_equiv.canonical
                seen.add(h)
                h = m[h]
    _code_hash_cache[mod_name] = h
    return h


_raw_hash_cache: dict[str, str] = {}


def _module_raw_hash(mod_name: str) -> str:
    """`_module_source_hash` 的原始值（不经等价登记换算）。"""
    if mod_name not in _raw_hash_cache:
        mod = importlib.import_module(mod_name)
        src = inspect.getsourcefile(mod)
        _raw_hash_cache[mod_name] = hashlib.sha256(
            code_only_text(Path(src).read_text(encoding="utf-8")).encode("utf-8")).hexdigest() if src else "nosrc"
    return _raw_hash_cache[mod_name]


def _fingerprint_name(mod_name: str) -> str:
    """进指纹的模块名。搬过家的模块（`code_equiv.MOVED`）、代码仍等价于搬家时登记的那一版时，
    用搬家前的名字，产物不过期；之后真改了代码，等价不再成立，用新名字，照常判过期。
    套书分叉出来的复制（`code_equiv.FORKED`，原模块还在）同理：复制还没改过时用原模块的名字。"""
    from .code_equiv import book_tables
    moved, forked = book_tables()
    h = _module_source_hash(mod_name)
    # 搬家与分叉可以接成链（书级代码：书仓模块 →搬自→ cv 里的套书副本 →分叉自→ 殿本模块），沿链走到头；
    # 每一跳都要求现在的代码仍等于登记的那一版。
    seen: set[str] = set()
    while mod_name not in seen:
        seen.add(mod_name)
        fk = forked.get(mod_name)
        if fk and h == fk[1]:
            mod_name = fk[0]        # 分叉复制没改过：按原模块记
            continue
        mv = moved.get(mod_name)
        if mv and h == mv[1]:
            mod_name = mv[0]        # 搬过家、代码没改过：按搬家前的名字记
            continue
        break
    return mod_name


def code_only_text(src: str) -> str:
    """源码去掉注释与 docstring、去掉空行与行尾空白后的文本（指纹用，不保证还是合法 Python）。

    做法是从原文里**挖掉区间**：docstring 区间由 ast 给，注释区间由 tokenize 给。
    不用 `ast.dump` / `ast.unparse`、也不把 token 拼起来——这几样的输出随 Python 小版本变
    （3.12 改了 f-string 的 token 化、3.13 改了 `ast.dump` 的缺省字段），会让不同机器算出不同指纹。
    """
    import ast
    import io
    import tokenize
    import warnings
    src = src.replace("\r\n", "\n")
    lines = src.split("\n")

    def char_col(ln: int, byte_off: int) -> int:          # ast 的列是 utf-8 字节偏移
        return len(lines[ln - 1].encode("utf-8")[:byte_off].decode("utf-8", "ignore"))

    spans: list[tuple[tuple[int, int], tuple[int, int]]] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                   # 老代码里的非法转义只是 SyntaxWarning
        tree = ast.parse(src)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and body:
            d = body[0]
            if isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant) and isinstance(d.value.value, str):
                spans.append(((d.lineno, char_col(d.lineno, d.col_offset)),
                              (d.end_lineno, char_col(d.end_lineno, d.end_col_offset))))
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            spans.append((tok.start, tok.end))
    buf = lines[:]
    for (sl, sc), (el, ec) in sorted(spans, reverse=True):   # 从后往前挖，前面的偏移不受影响
        if sl == el:
            buf[sl - 1] = buf[sl - 1][:sc] + buf[sl - 1][ec:]
        else:
            buf[sl - 1] = buf[sl - 1][:sc] + buf[el - 1][ec:]
            del buf[sl:el]
    return "\n".join(ln.rstrip() for ln in buf if ln.strip())


def rare_candidates_consumed(pipeline_steps: list[str], params_for: Callable, book) -> bool:
    """这条 pipeline 里有没有哪一步这次**真的**在读 `rare_candidates`（硬依赖，或开着的可选依赖）。"""
    for sid in pipeline_steps:
        if sid == "rare_candidates" or sid not in STEPS:
            continue
        spec = STEPS[sid].spec
        if "rare_candidates" in spec.consumes:
            return True
        if "rare_candidates" in live_optional_consumes(spec, params_for(sid), book):
            return True
    return False


def _page_list(pages: list[int], limit: int = 8) -> str:
    """日志里点名的页：`p3,p4,…` 最多 `limit` 个，多了写「等」。"""
    head = ",".join(f"p{p}" for p in pages[:limit])
    return head + (" 等" if len(pages) > limit else "")


def code_hash_of_module(mod_name: str) -> str:
    """单个模块的代码指纹（只认代码、经等价登记换算），给派生缓存的键用。"""
    return _module_source_hash(mod_name)[:16]


def code_hash(step: Step, book=None) -> str:
    """Step 模块＋`code_deps` 的代码指纹。给了 `book` 时，Step 模块表里被这册所属套书覆盖的模块换成套书自己的（`core/seg_set.replace_deps`）。"""
    mods = [type(step).__module__, *step.spec.code_deps]
    if book is not None:
        from .seg_set import replace_deps
        mods = replace_deps(book, mods)
    pairs = _collapse_splits(mods)
    h = hashlib.sha256()
    for name, mh in pairs:
        h.update(name.encode())
        h.update(mh.encode())
    return h.hexdigest()[:16]


def _collapse_splits(mods: list[str]) -> list[tuple[str, str]]:
    """模块表 → 进指纹的 (名字, 哈希) 序列。拆过的模块（`code_equiv.SPLITS`）：拆出来的几块都在表里、
    代码都还是拆分时那一版，就在第一块的位置合回一项（旧名＋旧哈希），其余几块去掉——产物不过期；
    任何一块之后真改了，就不合并，照常过期。"""
    from .code_equiv import SPLITS
    pairs = [(_fingerprint_name(m), _module_source_hash(m)) for m in mods]
    alias = {_split_alias(m): m for m in mods}
    alias = {a: m for a, m in alias.items() if a != m}      # 块表名 → 真模块（只有搬回 cv 的书仓模块）
    mods = [_split_alias(m) for m in mods]

    def _h(name: str) -> str:
        return _module_source_hash(alias.get(name, name))
    for old, (old_hash, parts) in SPLITS.items():
        idx = [mods.index(p) if p in mods else -1 for p, _ in parts]
        if -1 in idx or any(_h(p) != ph for p, ph in parts):
            continue
        first = min(idx)
        keep = [(i, pr) for i, pr in enumerate(pairs) if i == first or i not in idx]
        pairs = [((old, old_hash) if i == first else pr) for i, pr in keep]
        # 合回后的那一项按旧名记，后面的 SPLITS 条目可以把它当一块再合（书仓模块先改名回 cv 模块、再随 cv 的拆分合回）
        mods = [(old if i == first else mods[i]) for i, _ in keep]
    return pairs


def _split_alias(mod: str) -> str:
    """`SPLITS` 块表里认的名字：书仓模块搬回 cv（`code_equiv.MOVED` 的目标是 `guji_book.…`，2026-11-29 写本共用实现
    `impl/wenben`）、代码仍是搬家时那一版的，按搬家前的书仓模块名去配块表（书仓模块参与的合项不必再登一遍）；别的模块照旧。"""
    from .code_equiv import book_tables
    mv = book_tables()[0].get(mod)
    if mv and mv[0].startswith("guji_book.") and _module_source_hash(mod) == mv[1]:
        return mv[0]
    return mod


def _jsonable(v):
    """`book_deps` 取到的值 → 可稳定 json 化（Path 等按字符串）。"""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    return str(v)


def book_dep_values(step: Step, book: BookSpec) -> dict | None:
    """本步 `book_deps` 各字段的现值（记进 manifest，`status` 报过期原因用）；无 → None。"""
    if not step.spec.book_deps:
        return None
    return {k: _jsonable(getattr(book, k, None)) for k in sorted(step.spec.book_deps)}


_FORMAL_CV = re.compile(r"^\d+\.\d+\.\d+$")     # 正式版 cv_version（不带 .devN+g…／+dirty；同 cv_version.FORMAL_RE）


def _with_retired(params: BaseModel, d: dict) -> dict:
    """退役参数（`core/retired_params.py`）按登记值补回算指纹用的 dump，删掉的开关不让各册过期。表空时原样返回。"""
    from .retired_params import RETIRED, hash_extra, step_of_params
    if not RETIRED or not isinstance(d, dict):
        return d
    sid = step_of_params(params)
    extra = hash_extra(sid) if sid else {}
    return {**extra, **d} if extra else d


def params_hash(params: BaseModel, soft: tuple[str, ...] = (),
                path: tuple[str, ...] = (), *, seed_paths: bool = False) -> str:
    """参数指纹。`soft`（`StepSpec.soft_params`）、`path`（`StepSpec.path_params`）里的
    字段剔掉不算；两者都空的步与 2026-09-25 之前逐位相同。`context={"hash": True}` 让参数类分清
    「算指纹」与「重建参数用的 dump」（seed_admit 改过缺省的键只在算指纹时按旧缺省去，见 `_DUMP_DROP_HASH`）。"""
    d = _with_retired(params, params.model_dump(mode="json", context={"hash": True, "seed_paths": seed_paths}))
    for k in (*soft, *path):
        d.pop(k, None)
    return hashlib.sha256(json.dumps(d, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()[:16]


def param_parts(params: BaseModel, soft: tuple[str, ...] = (), path: tuple[str, ...] = ()) -> dict[str, str]:
    """参数逐字段的短哈希（剔除口径同 `params_hash`）。记进 manifest，不进指纹；`stale_reason` 用它点名变了的字段。"""
    d = _with_retired(params, params.model_dump(mode="json", context={"hash": True}))
    return {k: hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
            for k, v in sorted(d.items()) if k not in soft and k not in path}


def soft_values(step: Step, params: BaseModel) -> dict[str, str] | None:
    """这次跑的软参数取值（记进 manifest，`status` 比漂移用）；无软参数 → None。"""
    if not step.spec.soft_params:
        return None
    return {k: str(getattr(params, k, "")) for k in step.spec.soft_params}


def git_rev(repo: Path | None = None) -> str | None:
    try:
        root = repo or Path(__file__).resolve().parent.parent.parent
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


@dataclass
class PageOutcome:
    step: str
    page: int
    status: str            # ok | skipped | failed
    elapsed: float = 0.0
    error: str | None = None


@dataclass
class RunReport:
    book: str
    pipeline: str
    steps: list[str]
    pages: list[int]
    outcomes: list[PageOutcome] = field(default_factory=list)
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    stale_rulings: int = 0
    """新鲜跳过却有晚于产物的定字裁定没进产物的条数（`stale_hooks` 的警告口，只警告）。
    正式接口：`to_dict()["stale_rulings"]`（仅非 0 时出现）与 `["stale_ruling_pages"]`（{步 id: [页…]}）；
    日志行首关键字 `[stale_rulings]` 同义，给人看的行不当接口。"""
    stale_ruling_pages: dict = field(default_factory=dict)
    stale_rulings_unjudged: int = 0
    """另有多少条晚于产物的裁定格号对不上产物（重切、按 u 绑）、判不了是否吃进（`to_dict()["stale_rulings_unjudged"]`，仅非 0 时出现）。"""
    dropped_rulings: list = field(default_factory=list)
    """页表版本闸丢掉、又没有别的行顶着的**悬空**人裁（`core.dropped_rulings`）。正式接口：
    `to_dict()["dropped_rulings"]`＝`{"count": 悬空条数, "covered": 有顶替条数, "items": [{id, key, kind, shape, u}]}`，
    两个数都是 0 时不出现；`count>0` 的单子出口质检应标「成功但有悬空人裁」。"""
    dropped_rulings_covered: int = 0

    def counts(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for o in self.outcomes:
            d = out.setdefault(o.step, {"ok": 0, "skipped": 0, "failed": 0})
            d[o.status] = d.get(o.status, 0) + 1
        return out

    def to_dict(self) -> dict:
        return {
            "book": self.book, "pipeline": self.pipeline, "steps": self.steps,
            "pages": self.pages, "counts": self.counts(),
            "started_at": self.started_at, "finished_at": self.finished_at,
            "failed": [{"step": o.step, "page": o.page, "error": o.error}
                       for o in self.outcomes if o.status == "failed"],
            **({"stale_rulings": self.stale_rulings, "stale_ruling_pages": self.stale_ruling_pages} if self.stale_rulings else {}),
            **({"stale_rulings_unjudged": self.stale_rulings_unjudged} if self.stale_rulings_unjudged else {}),
            **({"dropped_rulings": {"count": len(self.dropped_rulings), "covered": self.dropped_rulings_covered,
                                    "items": self.dropped_rulings}}
               if self.dropped_rulings or self.dropped_rulings_covered else {}),
        }


_LIB_STORE_FP_CACHE: dict[tuple[str, int, int], str] = {}


def _without_u(data: bytes) -> bytes:
    """实例行去掉字格永久编号 u 后的字节（12-29）。u 只是格的身份标识，不影响认字，不该让库指纹变：
    文件里没有 u 键就原样返回（与加 u 列之前逐字节同）；有就逐行删掉 u，再按 `export_store` 的写法
    （sort_keys、ensure_ascii=False、默认分隔符）重写——等于这份库没盖号时导出的样子。"""
    if b'"u"' not in data:
        return data
    out = []
    for line in data.decode("utf-8").splitlines():
        if not line.strip():
            out.append(line)
            continue
        d = json.loads(line)
        if isinstance(d, dict) and "u" in d:
            d.pop("u")
            line = json.dumps(d, ensure_ascii=False, sort_keys=True)
        out.append(line)
    return ("\n".join(out) + ("\n" if data.endswith(b"\n") else "")).encode("utf-8")


def _lib_store_token(font: dict) -> str:
    """库字档（`font.charset.lib_chars`）用的库内容指纹：`font.real_proto.stores`（缺省本书 `output/glyph_store`）
    下 `instances/*.jsonl` 的内容 sha256。路径解析与 `clustering.cnn_candidates.book_real_proto` 同一口径
    （相对路径按工作区根）；写在 core 里是因为 core 不许反过来 import clustering。库不存在时是 `none`。"""
    from .workspace import workspace_root
    stores = ((font.get("real_proto") or {}).get("stores")) or ["output/glyph_store"]
    base = workspace_root() or cv_root()
    parts = []
    for st in stores:
        d = Path(st)
        d = (d if d.is_absolute() else base / d) / "instances"
        if not d.exists():
            continue
        for jf in sorted(d.glob("*.jsonl")):
            stt = jf.stat()
            key = (str(jf), stt.st_size, stt.st_mtime_ns)
            fp = _LIB_STORE_FP_CACHE.get(key)
            if fp is None:
                fp = _LIB_STORE_FP_CACHE[key] = hashlib.sha256(_without_u(jf.read_bytes())).hexdigest()[:16]
            parts.append(f"{jf.name}:{fp}")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12] if parts else "none"


#: 双线版框下端剥层修订号（见 `_self_payload` 里 `frame_layer_rev` 一段）。改 `impl/keben/column.py` 里
#: `frame_layers` 下端 ≥2 才走到的剥层判据、又登了 code_equiv 时 +1。
#: 1：cv #1891，下端第三道线只认边距证据，末字「二／三」下横不再被当框剥掉（殿本 ZM 报，2026-11-25）。
#: 2：CV1 补 #1891，第三道候选离 Step1 内框线 >10 行的也只认边距证据（vol04 p207c6、vol05 p149c6 等末字下横离内框线 13 行白）。
#: 3：CV1，第三道里通栏发丝线（≤3 行厚、跨度 ≥0.7）直接剥（vol17 p14c9 空列底 1px 细线，CV0 报）。
#: 4：CV1，上端内缩第一道线（非粗框条）之后 32 行内又见墨当字的笔画，不剥（vol16 p164c3「三」被剥成「一」）。
FRAME_LAYER_REV = 4


#: 按页进指纹的册字段（2027-01-02，page_layout 第 3b 步）：`layout_hints` 只取本页那一项进指纹，改一页只过期这一页。
#: 旧口径（整表）仍认（`has_legacy_form` → `legacy_fingerprint`），旧产物照算新鲜、跑批时就地改写。
PER_PAGE_BOOK_DEPS = frozenset({"layout_hints"})


def _per_page_dep(key: str, book: BookSpec, page: int):
    if key == "layout_hints":
        from ..utils.layout_hints import parse_layout_hints
        import dataclasses as _dc
        h = parse_layout_hints(getattr(book, "layout_hints", None)).get(int(page))
        return {"page": int(page), "hint": _dc.asdict(h) if h is not None else None}
    raise KeyError(key)


def _has_per_page_deps(step: Step, book: BookSpec) -> bool:
    return any(k in PER_PAGE_BOOK_DEPS and getattr(book, k, None) for k in (step.spec.book_deps or ()))


def _self_payload(step: Step, book: BookSpec, ph: str, page: int | None = None) -> dict:
    """指纹里**不含上游**的那部分：步 id、版本、参数、代码、册配置。
    `fingerprint` = 它 + 上游 sha；`self_hash` = 只有它（格级复用的判据，见 core/reuse.py）。
    键集与 2026-09-20 之前的 `fingerprint` payload 逐位相同，现有产物指纹不变。"""
    payload = {"step": step.spec.id, "version": step.spec.version, "params": ph,
               "code": code_hash(step, book=book)}
    # 册配置里影响产物的字段（`StepSpec.book_deps`）也要进指纹，否则改了
    # yaml 已有产物会照报「新鲜」。空 tuple（绝大多数步）时不写这个键，
    # 保证现有产物的指纹逐位不变、不触发全量重跑。
    if step.spec.book_deps:
        payload["book"] = book_dep_values(step, book)
        if page is not None and _has_per_page_deps(step, book):     # 新口径：按页册字段只放本页那一项
            payload["book"] = {k: (_jsonable(_per_page_dep(k, book, page)) if k in PER_PAGE_BOOK_DEPS else v)
                               for k, v in payload["book"].items()}
    # `binarized_input` 换掉的是 `ctx.raw_page` 本身，**凡是读原图的步都受影响**
    # （Step1 版框、Step2 矫正、Step3 切格、Step4 收框…），没法靠某一步的
    # `book_deps` 覆盖全，所以在这里统一进指纹。
    # 只在开启时写这个键：关着的册（四庫等）指纹逐位不变，不触发全量重跑。
    if getattr(book, "ink", None) is not None:
        # 册级墨层（`utils/ink.py`，用户 11-17 定）：同 `bin_input` 的理由，换的是 `ctx.raw_page` 本身，统一进指纹；
        # 写了 `ink` 时 `binarized_input` 不起作用，所以不再写 `bin_input`。没写 `ink` 的册指纹逐位不变。
        payload["ink"] = book.ink.token()
    elif getattr(book, "binarized_input", False):
        payload["bin_input"] = True
    if getattr(book, "faint_binarize", ()) and getattr(book, "ink", None) is None:
        payload["faint_bin"] = [sorted(book.faint_binarize), int(book.faint_binarize_thr)]   # 点名页淡印转黑白（utils/faint_ink）；没写的册指纹逐位不变
    # 左右外框规则 `side_frame`（版面，2026-11-23）：只给 border_detect、且写了的册加键，没写的册指纹逐位不变
    # （不进 `book_deps`，同 rare_charset，见 core/ref_profile.py 模块头）。
    if step.spec.id == "border_detect" and getattr(book, "side_frame", None):
        payload["side_frame"] = dict(sorted(book.side_frame.items()))
    # 框型声明 `frame_declared`（2026-11-29，CV1）：只给 border_detect、且写了的册加键，没写的册指纹逐位不变（同 side_frame）。
    if step.spec.id == "border_detect" and getattr(book, "frame_declared", None):
        payload["frame_declared"] = dict(sorted(book.frame_declared.items()))
    # 双线版框下端剥层修订号（2c column_end，2026-11-25 CV0 定，cv #1891）：`impl/keben/column.py` 里只有册配置
    # `frame_layers.bottom >= 2` 才走到的剥层逻辑一改，模块哈希登 code_equiv（别的书逐字节不变、不白过期），
    # 再把这个修订号 +1，只让下端两层的册（现在只有殿本）从 column_end 起判过期。没声明两层的册不写这个键，指纹逐位不变。
    if step.spec.id == "column_end" and int((getattr(book, "frame_layers", None) or {}).get("bottom", 1) or 1) >= 2:
        payload["frame_layer_rev"] = FRAME_LAYER_REV
    # 按页每列字数 `chars_per_line_pages`（2026-11-27，朱楓林集序页）：读每列格数的步，只在写了表的册加键（整张表），
    # 没写的册指纹逐位不变（不进 `book_deps`，同 side_frame）。
    if step.spec.id in _CPL_PAGES_STEPS and getattr(book, "chars_per_line_pages", None):
        payload["cpl_pages"] = {str(k): int(v) for k, v in sorted(book.chars_per_line_pages.items())}
    # Step5-b 的字表语料由册配置 `rare_charset` 指定（参校本属性 C 块）：只在写了的册加键，没写的册指纹逐位不变
    # （不进 `book_deps`，那会让所有册指纹变，见 core/ref_profile.py 模块头）。
    if step.spec.id == "rare_candidates" and getattr(book, "rare_charset", None):
        payload["rare_charset"] = book.rare_charset
    # 库字档（`font.charset.lib_chars`，缺省关）：字表跟着本书字形库里人裁的字走，库长了产物要过期。
    # 只在开着的册加键（库的内容指纹），没开的册指纹逐位不变。
    if step.spec.id == "rare_candidates":
        font = getattr(book, "font", None) or {}
        if (font.get("charset") or {}).get("lib_chars"):
            payload["lib_chars"] = _lib_store_token(font)
    # 册钉了语料库版本，且这一步读语料：整步带上版本号（`core/corpus_pin.CORPUS_STEPS`）。
    # 没钉的册不写这个键，指纹逐位不变。
    from .corpus_pin import step_pin_token
    tok = step_pin_token(step.spec.id, book)
    if tok:
        payload["corpus"] = tok
    # 书仓放行钩子 `admit_override.py`（2027-01-01）：只给 char_decide、且书仓有这个文件的册加键，没有的册指纹逐位不变。
    from .admit_override_token import PAYLOAD_KEY, step_token
    ov = step_token(step.spec.id)
    if ov:
        payload[PAYLOAD_KEY] = ov
    return payload


def _cover_extra(step: Step, book: BookSpec, page: int, params: BaseModel | None) -> dict | None:
    """border_detect 在 `bottom_bar_reslope` 开着时读册配置 `page_kinds.cover`（封面页不动下框），原先没进指纹
    （改 cover 不判过期）：按页补进 `pages` 键，只有封面页带，别的页指纹不变（CV0 12-22）。"""
    if step.spec.id != "border_detect" or not getattr(params, "bottom_bar_reslope", False):
        return None
    v = (getattr(book, "page_kinds", None) or {}).get("cover")
    if not v:
        return None
    from .page_params import _page_in
    return {"page_kinds.cover": True} if isinstance(v, (list, tuple)) and _page_in(v, page) else None


def fp_params_hash(step: Step, params: BaseModel, *, seed_paths: bool = False) -> str:
    """进指纹的参数哈希：按页字段（`core/page_params.PAGE_PARAMS`）按空算，改走按页键 `pages`。
    本步按页字段都空的册与 `params_hash` 逐位相同。"""
    from .page_params import core_params
    return params_hash(core_params(step.spec.id, params), step.spec.soft_params, step.spec.path_params,
                       seed_paths=seed_paths)


def _data_root_swaps(book: BookSpec | None = None) -> list[tuple[str, str]]:
    """`(现数据根, 另一种布局的数据根)`：迁到中心库的（数据目录）↔ git 书仓（工作区本身），两个方向都给。
    只给旧口径认等价用（`Engine._seed_path_legacy_fps`），问不到就空。"""
    try:
        from .workspace import central_data_dir, data_root, workspace_root
        ws = workspace_root()
        dr = data_root(ws) if ws is not None else None
        if ws is None or dr is None:
            return []
        import re
        m = re.search(r"^id:[ \t]*['\"]?([A-Za-z0-9._-]+)", (Path(ws) / "workspace.yaml").read_text(encoding="utf-8"), re.M)
        if not m:
            return []
        cd = central_data_dir(m.group(1), os.environ.get("GUJI_DATA_BRANCH") or "main")
        alts = {str(cd), str(ws)} - {str(dr)}
        return [(str(dr), a) for a in sorted(alts)]
    except Exception:  # noqa: BLE001
        return []


def has_legacy_form(step: Step, book: BookSpec, params: BaseModel | None) -> bool:
    """本步本册新旧两种指纹口径会不会不同（按页字段有非空的，或 border_detect 封面表在用）。"""
    from .page_params import has_page_values
    if has_page_values(step.spec.id, params):
        return True
    if _has_per_page_deps(step, book):
        return True
    return (step.spec.id == "border_detect" and bool(getattr(params, "bottom_bar_reslope", False))
            and bool((getattr(book, "page_kinds", None) or {}).get("cover")))


def _page_tokens(step: Step, book: BookSpec, page: int, params: BaseModel | None = None,
                 legacy: bool = False) -> dict[str, str]:
    """按页进指纹的键：参校本形态（`ref_profile`）、页级开关表（`page_switch`，`core/page_switch.py`）、
    按页型回拉先验时本页是否职名页（`period_kind`）、free 版式按列钉子的页摘要（`free_pins`，只 cell_cut 且 col_pins 开着）、
    按页参数（`pages`，`core/page_params.py`；`legacy=True` 时不写＝12-22 之前的旧口径）。没有就空，指纹逐位不变。"""
    from .page_switch import token as _ps_token
    out = {}
    if not legacy:
        from .page_params import page_token as _pp_token
        pt = _pp_token(step.spec.id, params, page, _cover_extra(step, book, page, params))
        if pt:
            out["pages"] = pt
    pk = period_kind_token(params, book, page)
    if pk:
        out["period_kind"] = pk
    gx = guanxian_token(step, book, page)       # 新旧口径都带：旧条目（没这个键）判过期，官衔页才会重算
    if gx:
        out["guanxian"] = gx
    tok = ref_profile_token(step, book, page)
    if tok:
        out["ref_profile"] = tok
    plt = page_layout_token(step, book, page)
    if plt:
        out["page_layout"] = plt
    ps = _ps_token(book, step.spec.id, page)
    if ps:
        out["page_switch"] = ps
    if step.spec.id == "char_decide":       # 排除失效名单：只含失效格的页写键（`clustering/exclusion_lift.py`），其余页指纹逐位不变
        from .exclusion_lift_token import page_token as _el_token
        from .workspace import exclusions_path as _ex_default
        el = _el_token(step.spec.id, book.id, page, getattr(params, "exclusions", "") or str(_ex_default()))
        if el:
            out["exclusion_lift"] = el
    from .stroke_moves import token as _sm_token
    sm = _sm_token(step.spec.id, params, book.id, page)      # 笔画归属表：只有要挪格界的页写键
    if sm:
        out["stroke_moves"] = sm
    if step.spec.id == "cell_cut" and getattr(params, "col_pins", False):    # free 版式按列钉字界（钉子是裁决表数据，按页摘要进指纹）
        from .free_pins_token import page_pins_token
        fp = page_pins_token(book.id, page)
        if fp:
            out["free_pins"] = fp
    return out


#: 官衔页代码版本：官衔页（册配置 page_kinds.guanxian，即 border_detect_gate.guanxian_pages）上这几步的产物随官衔页专用代码变
#: （column_geometry 列窗／页级先验、row_segment 名单列列内切分 seg.guanxian_cut、row_segment_gate 待审旗），
#: 而指纹登记成了「非官衔页逐字节同」。所以官衔页按页带此键，之后改官衔页代码就把它升一号；非官衔页不写键、指纹逐位不变。
GUANXIAN_STEPS = frozenset({"column_geometry", "row_segment", "row_segment_gate"})
GUANXIAN_CODE_VER = "v1"       # v1＝12-25 列窗宽窄不等＋need=1＋seg.guanxian_cut 列内切分（CV2）


def guanxian_token(step: Step, book: BookSpec, page: int) -> str | None:
    """本页在册配置的官衔页名单里、且本步是 `GUANXIAN_STEPS` 之一：给 `GUANXIAN_CODE_VER`；其余 None（不写键）。
    只读册自己的 params：官衔页名单只写册层（`page_kinds.guanxian`），写进套书缺省读不到。"""
    if step.spec.id not in GUANXIAN_STEPS:
        return None
    raw = ((getattr(book, "params", None) or {}).get("border_detect_gate") or {}).get("guanxian_pages")
    if not raw:
        return None
    from .page_params import _page_in
    return GUANXIAN_CODE_VER if _page_in(raw, page) else None


def period_kind_token(params: BaseModel | None, book: BookSpec, page: int) -> str | None:
    """`period_prior_tol_kinds`（column_geometry／column_gate）开着时，本页若是册配置点名的职名页
    （`row_segment.roster_pages`，别的步的参数，不在本步 params_hash 里）给 `"roster"`、卷首题名页
    （`juanshou_pages`，本步软参数，同样不在 params_hash 里）给 `"juanshou"`，其余 None。
    这样改名单只让进出名单的那几页过期；开关关着（None）时不写键，指纹逐位不变。"""
    if getattr(params, "period_prior_tol_kinds", None) is None:
        return None
    from .book import _expand_pages
    rp = ((getattr(book, "params", None) or {}).get("row_segment") or {}).get("roster_pages") or []
    if rp and page in set(_expand_pages(list(rp))):
        return "roster"
    jp = getattr(params, "juanshou_pages", None) or []
    if jp and page in set(_expand_pages(list(jp))):
        return "juanshou"
    return None


def ref_profile_token(step: Step, book: BookSpec, page: int) -> str | None:
    """按页进指纹的参校本形态（`StepSpec.ref_profile_aware`）：声明了非 column 的页给 `"<kind>:<ref>"`，其余 None
    （不写键，指纹逐位不变）。不进 `self_hash`——读它的步（align_ref、row_segment）不做格级复用。"""
    if not step.spec.ref_profile_aware:
        return None
    prof = getattr(book, "reference_profile", None)
    return prof.page_token(page) if prof is not None else None


def page_layout_token(step: Step, book: BookSpec, page: int) -> str | None:
    """按页进指纹的 page_layout 参数（`StepSpec.page_layout_keys`）：本页、各块、各列写明了的那几项；都没写 → None（不写键）。"""
    keys = getattr(step.spec, "page_layout_keys", ())
    if not keys or not getattr(book, "page_layout_layers", ()):
        return None
    r = book.page_layout_at(page)

    def pick(x):
        return {k: x[k] for k in keys if x.explicit(k)}
    got = {"page": pick(r), "blocks": [pick(b) for b in r.blocks],
           "columns": {str(c): pick(x) for c, x in sorted(r.columns.items())}}
    if not (got["page"] or any(got["blocks"]) or any(got["columns"].values())):
        return None
    return _hash24(_jsonable(got))


def _hash24(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]


def self_hash(step: Step, book: BookSpec, params: BaseModel) -> str:
    """本步自身的指纹（不含上游）。引擎写进 `ManifestEntry.self_hash`，
    `RunContext`（含并行 worker 里没有 Engine 的那份）也能独立算出同一个值。"""
    payload = _self_payload(step, book, params_hash(params, step.spec.soft_params,
                                                    step.spec.path_params))
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]


class Engine:
    def __init__(self, book: BookSpec, pipeline: Pipeline,
                 store: ProductStore | None = None, cache: ImageCache | None = None,
                 params: dict[str, dict] | None = None,
                 log: Callable[[str], None] | None = None):
        self.book = book
        self.pipeline = pipeline
        from . import model_override        # 钉了 model: 且仓里模型内容不同：读模型的缺省路径改指本册缓存
        model_override.activate(book)
        self.store = store or ProductStore()
        self.cache = cache or ImageCache()
        self.log = log or (lambda s: print(s, flush=True))
        # 参数五层：Step 默认值 < 管线 yaml 的 `params:` < 套书缺省 `books/<套书>/defaults.yaml`
        # （2026-11-03 方案 B 第一期，`core/pipeline.base_param_layers`） < 册配置的 `params:`
        # （工作区基础配置 ∪ 册 yaml ∪ `--override`，`BookSpec.params`） < 调用方覆盖（CLI `--params` /
        # 控制台表单）。同一 Step 几层都有时按字段合并，上层优先。册配置里写 `null` 的字段 = 去掉下层
        # （管线 yaml）的值、回到 Step 默认（doc/design/册配置分层与运行覆盖.md 3.2）。
        # 2026-11-03 起册配置在字典层面叠在管线 yaml 之上：以前册配置靠 `_with_book_params` 事后补，
        # 管线 yaml 写过的字段算「显式」被跳过，管线反倒压过册配置（与文档顺序相反）。
        resolved = resolve_params(pipeline, book, params)
        self.ctx = RunContext(book, self.store, self.cache, resolved, self.log, pipeline=pipeline)
        self._rev = git_rev()
        from .cv_version import manifest_fields
        from .workspace import central_rev
        #: 每条 manifest 记生成它的 cv 版本与完整 commit（版本号规矩第五节，GUJI-577），
        #: 和当时本机数据对应的中心库版本（字形库、人裁的内容版本；不进指纹）
        self._cv = {**manifest_fields(), "db_rev": central_rev()}
        from .book_config import OVERRIDE_ENV
        import os
        if os.environ.get(OVERRIDE_ENV):        # 运行覆盖原文记进产物，说得清这次不是按册 yaml 跑的；没覆盖时 manifest 不变
            self._cv["config_overrides"] = os.environ[OVERRIDE_ENV]

    # ── 图像内容摘要（core/image_sha.py）─────────────────────────────
    def _produced_images(self, step: Step, key: str) -> dict[str, str] | None:
        out = {}
        for k in step.spec.produces:
            if kind_of(k).storage == "image_cache":
                dg = image_sha.page_digest(self.ctx.cache, self.book.id, k, key)
                if dg:
                    out[k] = dg
        return out or None

    def _upstream_images(self, step: Step, key: str) -> dict[str, str] | None:
        """本步读的图，上游 manifest 现在记的摘要；上游没记的种类不出现（＝未知）。"""
        kinds = list(step.spec.consumes) + list(live_optional_consumes(step.spec, self._params(step), self.book))
        kinds += image_sha.EXTRA_IMAGE_READS.get(step.spec.id, ())
        kinds += [image_sha.ALSO_READS[k] for k in kinds if k in image_sha.ALSO_READS]
        out = {}
        for k in kinds:
            if k == "raw_page" or not self.pipeline.provides(k) or kind_of(k).storage != "image_cache":
                continue
            ent = self.store.manifest(self.book.id, self.pipeline.producer_of(k).spec.id).get(key)
            if ent is not None and ent.status == "ok" and ent.images and k in ent.images:
                out[k] = ent.images[k]
        return out or None

    def images_changed(self, step: Step, page: int, entry: ManifestEntry | None) -> list[str]:
        """上游现在记着图摘要、而本条目记的不同**或没记**的种类。上游没记 → 不算（未知）。

        「本条目没记」也算：上游记了摘要＝它用带摘要的版本重写过图，本条目是那之前的结果，对着哪版图不知道
        （CV2 12-23：020 旧底 30 页里 22 页列图重写后仍整页跳过，定字差 20 格）。"""
        if entry is None:
            return []
        now = self._upstream_images(step, page_key(page)) or {}
        old = entry.upstream_images or {}
        return sorted(k for k, v in now.items() if old.get(k) != v)

    def _stamp_cache(self, step: Step, key: str, sha: str, images: dict[str, str] | None = None) -> None:
        """这一步刚写完一页产物：它顺手 `cache.put` 的图像类缓存，记上「对着这版产物切的」戳。"""
        for k in step.spec.produces:
            if kind_of(k).storage == "image_cache":
                self.ctx.cache.set_page_stamp(self.book.id, k, key, image_stamp(sha, images, k))

    # ── 按 book 配置关掉的可选步骤 ───────────────────────────────────────
    def _enabled(self, steps: list[str]) -> list[str]:
        """过滤掉本书没开启的可选步骤：

        - `rare_candidates`（Step5-b 生僻字候选）**没有任何下游真正在读它时**（2026-10-01）：
          读它的只有 `seed_admit.rare_ref` 与 `context_decide.rare_topk`，缺省都关；两个都关的
          书（vol02/vol03）跑它是白花时间——vol03 104 页 ≈12 分钟，而且指纹里带着字形库内容
          （`real_proto`），每次导出字形库都会让它整册过期重算。审字卡上的「查候选」走
          `/api/rare` 现算，不读这一步的产物。

        - 声明了 `StepSpec.enabled_by` 的步骤：那个参数字段为假就跳过（2026-11-27，3b glyph_near／收尾 glyph_analyzer 缺省关）。

        只跳过执行，不改 pipeline 拓扑，下游本来就处理得了「这一路证据没有」。"""
        out = [s for s in steps
               if not STEPS[s].spec.enabled_by
               or getattr(self.ctx.params_for(STEPS[s]), STEPS[s].spec.enabled_by, None)]
        if "rare_candidates" in out and not rare_candidates_consumed(
                self.pipeline.steps, lambda sid: self.ctx.params_for(STEPS[sid]), self.book):
            out = [s for s in out if s != "rare_candidates"]
        return out

    def _default_steps(self, steps: list[str] | None) -> tuple[list[str], bool]:
        """`steps` 为 None（调用方走默认整条 pipeline）时应用可选步骤开关；
        调用方显式点名了子集（如控制台单独跑 `rare_candidates` 调试）则原样
        尊重——开关只管「常规批量跑不跑」，不挡人手工点名。返回
        (steps, was_default)。"""
        if steps is None:
            return self._enabled(self.pipeline.steps), True
        return steps, False

    # ── 指纹 ─────────────────────────────────────────────────────────
    def upstream_shas(self, step: Step, page: int) -> dict[str, str] | None:
        """{kind: sha}；**硬依赖**（`consumes`）任一缺失返回 None（blocked）。

        `optional_consumes` 里的可选上游缺席不阻塞，只是不进指纹——在的时候照常
        进，所以它一改下游照样过期；不在的时候下游按"这一路证据没有"跑（见
        `StepSpec.optional_consumes`）。
        """
        out: dict[str, str] = {}
        for kind in step.spec.consumes:
            sha = self._upstream_sha(kind, page)
            if sha is None:
                return None
            out[kind] = sha
        # 带开关的可选上游（`StepSpec.optional_consumes_when`）开关关着时不进指纹
        for kind in live_optional_consumes(step.spec, self._params(step), self.book):
            sha = self._upstream_sha(kind, page)
            if sha is not None:
                out[kind] = sha
        return out

    def _live_upstream(self, step: Step) -> list[str]:
        """过期传播用的直接上游：`Pipeline.upstream` 减去「只因开关关着的可选上游
        才连上」的那些步（`StepSpec.optional_consumes_when`）。开关关着时 5-b 过期不该
        把 `align_ref` 等标成 `upstream_stale`——它们这次根本不读 5-b。"""
        ups = self.pipeline.upstream(step.spec.id)
        off = set(step.spec.optional_consumes) - set(
            live_optional_consumes(step.spec, self._params(step), self.book))
        if not off:
            return ups
        wants = set(step.spec.consumes) | (set(step.spec.optional_consumes) - off)
        needs = self.pipeline.needs.get(step.spec.id, [])
        return [u for u in ups if (_produces(STEPS[u], self.pipeline.steps) & wants) or u in needs]

    def _upstream_sha(self, kind: str, page: int) -> str | None:
        """一个上游种类这一页的 sha，拿不到返回 None（调用方决定算不算阻塞）。"""
        if kind == "raw_page":
            p = effective_raw_path(self.book, page)
            if not p.exists():
                return None
            return self.store.raw_sha(self.book.id, p)
        if not self.pipeline.provides(kind):     # 这条管线里没有生产者的可选上游：永远缺席
            return None
        prod = self.pipeline.producer_of(kind)
        entry = self.store.manifest(self.book.id, prod.spec.id).get(page_key(page))
        # 上游这一页最近一次跑失败了：盘上那份是更早一轮的旧产物（换源 vol23 p10 新图拿旧图版框切了 74 格），
        # 不能拿来接着跑，按缺失处理，下游判 blocked
        if entry and entry.status == "failed":
            return None
        if entry and entry.status == "ok" and entry.sha256 and \
                self.store.exists(self.book.id, prod.spec.id, page_key(page)):
            return entry.sha256
        return self.store.sha(self.book.id, prod.spec.id, page_key(page))

    def optional_gaps(self, step: Step, pages: list[int]) -> list[dict]:
        """开关开着、可选上游却缺产物的页（overview#429）。

        `optional_consumes_when` 的上游缺席时步骤照跑（不阻塞、不进指纹），只是那一路
        证据没有——典型是 `seed_admit.rare_ref` 开着而 Step5-b `rare_candidates` 没跑：
        seed_admit 照常出结果，`rare_ref` 通道 0 格，看着像开了，其实没生效。这里只**报**，
        不改放行逻辑、不改指纹；5-b 补跑后它的 sha 进指纹，下游自然判过期重算。

        → `[{kind, producer, switches, missing: [页...]}]`，没有缺口返回 `[]`。"""
        on = gated_optional_on(step.spec, self._params(step), self.book)
        out: list[dict] = []
        for kind, switches in on.items():
            try:
                producer = self.pipeline.producer_of(kind).spec.id
            except Exception:  # noqa: BLE001 —— 这条 pipeline 里没有产出它的步：照样算缺
                producer = kind
            missing = [pg for pg in pages if self._upstream_sha(kind, pg) is None]
            if missing:
                out.append({"kind": kind, "producer": producer, "switches": switches,
                            "missing": missing})
        return out

    def missing_upstream(self, step: Step, page: int) -> list[str]:
        """真正缺的那些硬依赖——报错要点名它们，不是把 `consumes` 整串印出来。"""
        return [k for k in step.spec.consumes if self._upstream_sha(k, page) is None]

    def _params(self, step: Step) -> BaseModel:
        """`ctx.params_for(step)`；在 `status()` 里每步只算一次（`_pcache`）。

        参数模型构造时会现算库指纹（`glyph_match.db_fingerprint`、`seed_admit` 的人裁形状指纹……），
        库含字体域时一次要对 3 GB 的 glyph.db 做几回统计；`status()` 逐页逐步调，vol06 150 页
        `close-check` 1a 光这个就 98 s（GUJI-647）。一次 `status()` 之内库不变，缓存只活在这一次调用里，
        下一次查状态照样看得见人裁进库。跑批时同理，缓存只活在跑一步的期间（`_run_one_step`）。"""
        c = getattr(self, "_pcache", None)
        if c is None:
            return self.ctx.params_for(step)
        p = c.get(step.spec.id)
        if p is None:
            p = c[step.spec.id] = self.ctx.params_for(step)
        return p

    def fingerprint(self, step: Step, page: int) -> tuple[str | None, dict[str, str] | None, str]:
        """→ (指纹, 上游 sha, `params_hash`)。指纹里的参数哈希按页字段按空算（`fp_params_hash`），按页字段改走
        按页键 `pages`；返回的第三项仍是整表的 `params_hash`（记进 manifest、和条目比「参数变了」用）。"""
        ups = self.upstream_shas(step, page)
        p = self._params(step)
        ph = params_hash(p, step.spec.soft_params, step.spec.path_params)
        if ups is None:
            return None, None, ph
        php = fp_params_hash(step, p) if has_legacy_form(step, self.book, p) else ph
        payload = {**_self_payload(step, self.book, php, page), "upstream": ups, **_page_tokens(step, self.book, page, p)}
        fp = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
        return fp, ups, ph

    def legacy_fingerprint(self, step: Step, page: int) -> str | None:
        """12-22 之前的旧口径指纹（按页字段整表进参数哈希、没有 `pages` 键）。新旧口径相同时返回 None。
        只给过渡用：旧条目按它相符＝「整表和当时一样」，算新鲜（`fp_match`）。"""
        p = self._params(step)
        if not has_legacy_form(step, self.book, p):
            return None
        ups = self.upstream_shas(step, page)
        if ups is None:
            return None
        ph = params_hash(p, step.spec.soft_params, step.spec.path_params)
        # 册配置改写成 page_layout 时（`guji-cv book migrate`）记下的「改写后整表哈希 → 改写前整表哈希」：按页字段的字面写法
        # 变了（"3-51" 编成 [3, …, 51]），但页和值都没变；现在的整表哈希正是改写后那个，就用改写前的算旧口径，旧产物照认。
        # 参数另外改过，整表哈希就对不上，不换（照常过期）。
        lph = (getattr(self.book, "legacy_params_hash", None) or {}).get(step.spec.id)
        if lph and lph[0] == ph:
            ph = lph[1]
        payload = {**_self_payload(step, self.book, ph), "upstream": ups,
                   **_page_tokens(step, self.book, page, p, legacy=True)}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]

    def _seed_path_legacy_fps(self, step: Step, page: int) -> list[str]:
        """步提供 `legacy_param_variants` 时（group_decision：`seed` 路径口径，2027-01-01 前本机文件路径进参数哈希）的候选指纹。
        候选：路径原样，和把数据根换回另一种布局（中心库数据目录 ↔ git 书仓）各一份；各配新、旧两种按页口径。"""
        variants = getattr(step, "legacy_param_variants", None)
        if variants is None:
            return []
        p = self._params(step)
        cands = variants(p, _data_root_swaps(self.book))
        if not cands:
            return []
        ups = self.upstream_shas(step, page)
        if ups is None:
            return []
        forms = [False, True] if has_legacy_form(step, self.book, p) else [False]
        out = []
        for q in cands:
            ph = params_hash(q, step.spec.soft_params, step.spec.path_params, seed_paths=True)
            fph = fp_params_hash(step, q, seed_paths=True) if has_legacy_form(step, self.book, q) else ph
            for legacy in forms:
                payload = {**_self_payload(step, self.book, ph if legacy else fph), "upstream": ups,
                           **_page_tokens(step, self.book, page, q, legacy=legacy)}
                out.append(hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24])
        return out

    def _override_legacy_fp(self, step: Step, page: int) -> str | None:
        """没有 `admit_override` 键的旧口径指纹；书仓脚本不在 `admit_override_token.LEGACY_SHAS` 里时 None（照常过期）。"""
        from .admit_override_token import PAYLOAD_KEY, legacy_ok
        if not legacy_ok(step.spec.id):
            return None
        ups = self.upstream_shas(step, page)
        if ups is None:
            return None
        p = self._params(step)
        payload = {**_self_payload(step, self.book, fp_params_hash(step, p)), "upstream": ups,
                   **_page_tokens(step, self.book, page, p)}
        payload.pop(PAYLOAD_KEY, None)
        return _hash24(payload)

    def fp_match(self, step: Step, page: int, entry: ManifestEntry | None, fp: str | None) -> str | None:
        """条目指纹对不对得上：`"new"`＝新口径相符；`"legacy"`＝旧口径相符（过渡，算新鲜，跑批时就地改写）；None＝都不符。"""
        if entry is None or fp is None:
            return None
        if entry.fingerprint == fp:
            return "new"
        lfp = self.legacy_fingerprint(step, page)
        if lfp is not None and entry.fingerprint == lfp:
            return "legacy"
        if entry.fingerprint in self._seed_path_legacy_fps(step, page):
            return "legacy"
        ofp = self._override_legacy_fp(step, page)
        return "legacy" if ofp is not None and entry.fingerprint == ofp else None

    def _upgrade_entry(self, step: Step, page: int, entry: ManifestEntry, fp: str) -> None:
        """旧口径相符的条目就地改写成新口径指纹（产物、其余字段都不动）。"""
        import dataclasses
        self.store.manifest(self.book.id, step.spec.id).put(
            dataclasses.replace(entry, fingerprint=fp, page_params=self._pp_token(step, page)))

    def migrate_fingerprints(self, steps: list[str] | None = None, pages: list[int] | None = None,
                             write: bool = True) -> dict[str, dict]:
        """`guji-cv fp migrate`：旧口径相符的页改写成新口径（不重算）。返回每步
        {new: 已是新口径, upgraded: 改写了, unknown: 两种口径都不符且只差按页字段（配置改过，cv 判不了）, other: 别的原因不符}。"""
        from .page_params import fields_of
        pages = pages if pages is not None else self.book.resolve_pages("all")
        steps, _ = self._default_steps(steps)
        sids: list[str] = []
        for sid in steps:                                  # 闸不在 pipeline.steps 里，跟着它挂的步一起换
            sids.append(sid)
            gate = self.pipeline.gate_of(sid)
            if gate and gate.id in STEPS:
                sids.append(gate.id)
        out: dict[str, dict] = {}
        self._pcache = {}
        try:
            for sid in sids:
                step = STEPS[sid]
                row = {"new": 0, "upgraded": 0, "unknown": [], "other": 0}
                pf = set(fields_of(sid))
                for pg in pages:
                    entry = self.store.manifest(self.book.id, sid).get(page_key(pg))
                    if entry is None or entry.status != "ok":
                        continue
                    fp, _, ph = self.fingerprint(step, pg)
                    m = self.fp_match(step, pg, entry, fp)
                    if m == "new":
                        row["new"] += 1
                    elif m == "legacy":
                        row["upgraded"] += 1
                        if write:
                            self._upgrade_entry(step, pg, entry, fp)
                    elif entry.page_params is None and pf and self.pp_baseline_ok(step, entry):
                        # 指纹因别的原因对不上（多是旧版 cv 跑的产物），但按页字段整表没改过：补记本页值，以后改别的页
                        # 不会让这页报「参数变了」（`stale_reason`，code_ok 口径据此只让点名页过期）
                        row["baseline"] = row.get("baseline", 0) + 1
                        if write:
                            import dataclasses
                            self.store.manifest(self.book.id, sid).put(
                                dataclasses.replace(entry, page_params=self._pp_token(step, pg)))
                    elif fp is not None and pf and entry.param_parts is not None and entry.params_hash != ph:
                        now = param_parts(self._params(step), step.spec.soft_params, step.spec.path_params)
                        diff = {k for k in {*now, *entry.param_parts} if now.get(k) != entry.param_parts.get(k)}
                        if diff and diff <= pf:
                            row["unknown"].append(pg)
                        else:
                            row["other"] += 1
                    else:
                        row["other"] += 1
                out[sid] = row
        finally:
            self._pcache = None
        return out

    def self_hash(self, step: Step) -> str:
        return self_hash(step, self.book, self._params(step))

    def _pp_token(self, step: Step, page: int) -> str | None:
        """条目记的本页按页参数值（`ManifestEntry.page_params`）：本步没登记按页参数 → None；登记了、本页没命中 → ""。"""
        from .page_params import fields_of, page_token
        if not fields_of(step.spec.id) and step.spec.id != "border_detect":
            return None
        p = self._params(step)
        return page_token(step.spec.id, p, page, _cover_extra(step, self.book, page, p)) or ""

    def pp_baseline_ok(self, step: Step, entry: ManifestEntry) -> bool:
        """老条目（没记 `page_params`）跑时的按页参数整表与现在相同：按页字段的逐字段哈希（`param_parts`）都对得上，
        border_detect 用封面表时另要指纹旧口径相符（封面表不在 param_parts 里）。`fp-migrate` 据此给老条目补记本页值。"""
        from .page_params import fields_of
        if entry.param_parts is None:
            return False
        p = self._params(step)
        now = param_parts(p, step.spec.soft_params, step.spec.path_params)
        if any(now.get(f) != entry.param_parts.get(f) for f in fields_of(step.spec.id)):
            return False
        if step.spec.id == "border_detect" and has_legacy_form(step, self.book, p):
            return False                    # 封面表：cv 不知道当时的表，交给指纹旧口径（相符就整条改写）
        return True

    def _page_switch(self, step: Step, page: int) -> str | None:
        """条目记的页级开关 token（`ManifestEntry.page_switch`，不进指纹）。"""
        from .page_switch import token
        return token(self.book, step.spec.id, page)

    def _corpus_fields(self, step: Step) -> dict:
        """写进条目的语料钉（只给 `stale_reason` 用，不进指纹）：读语料的步记总号与内容串，没钉记 0／空串；别的步不记。"""
        from .corpus_pin import CORPUS_STEPS, step_pin_token
        if step.spec.id not in CORPUS_STEPS:
            return {}
        return {"corpus_pin": int(getattr(self.book, "corpus", None) or 0),
                "corpus": step_pin_token(step.spec.id, self.book) or ""}

    # ── 状态 ─────────────────────────────────────────────────────────
    def page_status(self, step: Step, page: int) -> tuple[str, ManifestEntry | None]:
        entry = self.store.manifest(self.book.id, step.spec.id).get(page_key(page))
        fp, _, _ = self.fingerprint(step, page)
        if fp is None:
            return BLOCKED, entry
        if entry is None or not self.store.exists(self.book.id, step.spec.id, page_key(page)):
            return (FAILED if entry and entry.status == "failed" else MISSING), entry
        if entry.status == "failed":
            return FAILED, entry
        if entry.invalidated:
            return STALE, entry        # 显式失效（人裁落定等），见 ManifestEntry.invalidated
        ok = self.fp_match(step, page, entry, fp) is not None     # 旧口径相符也算（过渡，见 core/page_params.py）
        if ok and self.images_changed(step, page, entry):
            return STALE, entry        # 上游只改了图、数值没变（core/image_sha.py）
        if ok and self._unapplied_pins(step, page):
            return STALE, entry        # 本页有钉子没用上（钉子不进指纹，见 `_unapplied_pins`）
        return (FRESH if ok else STALE), entry

    def _warn_skipped(self, step: Step, page: int, entry, report: "RunReport") -> None:
        """新鲜跳过的页：本步登记了「跳过时警告」（`core/stale_hooks.register_warn`）的，问回调这页有没有晚于产物、
        却没吃进产物的裁定；有就打一行警告、报告里记数。**只警告**：不动指纹、不改产物、不判过期，跳过照旧。
        回调出错一律当没有（警告不能拦跑批）。"""
        fn = stale_hooks.get_warn(step.spec.id)
        if fn is None:
            return
        try:
            got = fn(self, step, page, entry.ts)
        except Exception as ex:  # noqa: BLE001 —— 警告不能拦跑批，但出错要留痕（一册一步只打一次）
            seen = self.__dict__.setdefault("_warn_err_logged", set())
            if step.spec.id not in seen:
                seen.add(step.spec.id)
                self.log(f"  ⚠ [stale_rulings] 读裁定失败，本册警告不可用：{type(ex).__name__}")   # 接口文案，见下
            return
        hits = [h for h in got or [] if not h.get("unjudged")]
        unj = [h for h in got or [] if h.get("unjudged")]
        if not hits and not unj:
            return
        report.stale_rulings += len(hits)
        report.stale_rulings_unjudged += len(unj)
        if hits:
            report.stale_ruling_pages.setdefault(step.spec.id, []).append(page)
        eg = "、".join(str(h.get("key")) for h in hits[:3])
        head = (f"{len(hits)} 条晚于这页产物的定字裁定没进产物（最新 {max(str(h.get('ts')) for h in hits)}，如 {eg}）"
                if hits else "没有可判的晚于产物的裁定")
        tail = f"；另有 {len(unj)} 条晚于产物的裁定格号对不上（重切或按 u 绑），未判" if unj else ""
        # **接口文案（manager 按此解析日志行，改前先通知 GM2）**：行首「⚠ [stale_rulings] <步> p<页>:」、
        # 「晚于这页产物」、「另有 N 条…未判」、「读裁定失败，本册警告不可用」；测试 tests/decide/test_char_decide_ruling_warn.py 锁了原文。
        self.log(f"  ⚠ [stale_rulings] {step.spec.id} p{page}: {head}{tail}；跳过照旧，要吃进请 --force"
                 f"（仅限本机已有的裁定：没 guji db pull 的看不到）")

    def _unapplied_pins(self, step: Step, page: int) -> list[int]:
        """本步登记了「额外过期检查」（`core/stale_hooks`）的，返回本页要判过期的列号；没登记的步恒为空。

        目前只有 row_segment 登记（钉子不进指纹，判据在 `steps/row_segment_pins.py`）；core 不认识具体的步。"""
        fn = stale_hooks.get(step.spec.id)
        return fn(self, step, page) if fn is not None else []

    #: 册改名标记（guji-manager `ops/rename_volume`，11-27 用户定老书 cv 册名「只改、不重跑」）：
    #: `<产物根>/<册>/_renamed.json` 记着改写前后的产物 sha 对照表。
    RENAME_MARKER = "_renamed.json"

    def _rename_marker_path(self) -> Path:
        return Path(self.store.root) / self.book.id / self.RENAME_MARKER

    def _rename_marker(self) -> dict:
        """改名标记 `<产物根>/<册>/_renamed.json`（manager `ops.rename_volume` 写）。没有或读不了 → 空。"""
        mk = getattr(self, "_rename_mk", None)
        if mk is None:
            mk = {}
            p = self._rename_marker_path()
            if p.exists():
                try:
                    mk = json.loads(p.read_text(encoding="utf-8")) or {}
                except (OSError, ValueError):
                    mk = {}
            self._rename_mk = mk
        return mk

    def _rename_inverse(self) -> dict[str, str]:
        """改名标记里的对照表反过来：改写后 sha → 改写前 sha。没改过名 → 空表。"""
        inv = getattr(self, "_rename_inv", None)
        if inv is None:
            inv = {v: k for k, v in (self._rename_marker().get("shamap") or {}).items()}
            self._rename_inv = inv
        return inv

    def _rename_params_ok(self, step: Step, entry: ManifestEntry) -> bool:
        """参数对不上，但变了的每个字段都是改名时封存过的「旧值→新值」（`seal_rename`）：
        改名改写了参数指纹读的文件（如 `crop_exclusions.jsonl` 里的格号），内容只差册名。
        封存之后这些文件再变（新人裁），新值对不上封存值，照常过期。"""
        sealed = (self._rename_marker().get("sealed") or {}).get(step.spec.id) or {}
        if not sealed or entry.param_parts is None:
            return False
        now = param_parts(self._params(step), step.spec.soft_params, step.spec.path_params)
        diff = [k for k in {*now, *entry.param_parts} if now.get(k) != entry.param_parts.get(k)]
        return bool(diff) and all(list(sealed.get(k) or ()) == [entry.param_parts.get(k), now.get(k)]
                                  for k in diff)

    #: 封存只认这几类参数：都是「按文件内容自动填的指纹」，改名改写那些文件就会变；手写的参数不封。
    SEAL_SUFFIX = "_fingerprint"

    def seal_rename(self, pages: list[int] | None = None,
                    keys: set[str] | None = None) -> dict[str, dict[str, list]]:
        """改名刚做完时调一次：各步现算参数与产物条目比，只因 `*_fingerprint` 字段变了的，
        把「条目记的旧值→现在的新值」记进改名标记的 `sealed`，`status` 据此认作改名带来的变化。
        同一字段各页旧值不一致（本来就新旧混杂）的不封。`keys` 给了就只封这几个字段——**只封确实被改名改写了
        来源文件的指纹**（如 `exclusions_fingerprint`：`crop_exclusions.jsonl` 里有格号）；`human_fingerprint`
        读的是字形库 `v2:` 实例 id，改名不碰，它变了是改名前后真有新人裁，不该封。返回 {步: {字段: [旧, 新]}}，写回标记。"""
        mk = self._rename_marker()
        if not mk:
            raise FileNotFoundError(f"{self._rename_marker_path()} 不存在：这册没改过名，不用封存")
        pages = pages if pages is not None else self.book.resolve_pages("all")
        steps, _ = self._default_steps(None)
        out: dict[str, dict[str, list]] = {}
        self._pcache = {}
        try:
            for sid in steps:
                step = self.pipeline.step(sid)
                now = param_parts(self._params(step), step.spec.soft_params, step.spec.path_params)
                olds: dict[str, set] = {}
                for pg in pages:
                    _, entry = self.page_status(step, pg)
                    if entry is None or entry.param_parts is None:
                        continue
                    for k in {*now, *entry.param_parts}:
                        if now.get(k) != entry.param_parts.get(k):
                            olds.setdefault(k, set()).add(entry.param_parts.get(k))
                sealed = {k: [next(iter(v)), now.get(k)] for k, v in sorted(olds.items())
                          if k.endswith(self.SEAL_SUFFIX) and len(v) == 1 and (keys is None or k in keys)}
                if sealed:
                    out[sid] = sealed
        finally:
            self._pcache = None
        mk = {**mk, "sealed": out, "sealed_ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        self._rename_marker_path().write_text(json.dumps(mk, ensure_ascii=False, indent=1), encoding="utf-8")
        self._rename_mk = mk
        return out

    def rename_only(self, step: Step, page: int, entry: ManifestEntry | None, code_ok: bool = False) -> bool:
        """这一页过期只因册改名改写了上游产物：把现在的上游 sha 按改名对照表换回改写前的，指纹与条目逐位相同。
        代码、参数、册配置有任何一样变了都对不上，照常过期。只给 `status` 用（`run` 照旧按指纹重跑）。
        `code_ok`（同 `_page_status_row`）：换回后上游与条目记的相同、参数没变、产物记着正式版 cv_version，
        代码或版本另外变了也算（就是「改名」＋「在跑它的那个版本下新鲜」两条叠加）。"""
        inv = self._rename_inverse()
        if not inv or entry is None or entry.invalidated:
            return False
        _, ups, ph = self.fingerprint(step, page)
        if not ups:
            return False
        old = {k: inv.get(v, v) for k, v in ups.items()}
        if entry.params_hash != ph and self._rename_params_ok(step, entry):
            ph = entry.params_hash            # 参数只差封存过的改名变化：按条目记的参数比
        elif old == ups:
            return False
        p = self._params(step)
        # 新口径（按页字段走 `pages` 键）与旧口径（整表进参数哈希）都认，同 `fp_match`；参数按条目比时 ph 是整表的
        forms = [(ph, _page_tokens(step, self.book, page, p, legacy=True), None)]
        if has_legacy_form(step, self.book, p) and ph == params_hash(p, step.spec.soft_params, step.spec.path_params):
            forms.append((fp_params_hash(step, p), _page_tokens(step, self.book, page, p), page))
        else:
            forms.append((ph, _page_tokens(step, self.book, page, p), page))
        for php, toks, pg in forms:
            payload = {**_self_payload(step, self.book, php, pg), "upstream": old, **toks}
            if hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24] == entry.fingerprint:
                return True
        now = book_dep_values(step, self.book)
        return (code_ok and (entry.upstream or {}) == old and entry.params_hash == ph
                and (now is None or entry.book is None or entry.book == now)
                and bool(_FORMAL_CV.match(entry.cv_version or "")))

    def stale_reason(self, step: Step, page: int, entry: ManifestEntry | None) -> str | None:
        """指纹对不上时说清是哪一样变了（#174）。按能分辨的粒度报：显式失效 > 册配置
        （`book_deps` 值，只有记过 `entry.book` 的条目才分得出）> 参数 > 上游产物 > 代码/版本。
        册配置那条写成「册配置 period_prior 180→204」，调用方直接拿去印。"""
        if entry is None:
            return None
        if entry.invalidated:
            return f"显式失效：{entry.invalidated}"
        fp, ups, ph = self.fingerprint(step, page)
        if fp is None:
            return None
        if self.fp_match(step, page, entry, fp) is not None:
            changed = self.images_changed(step, page, entry)
            if changed:
                return "上游图变了：" + "、".join(changed)
            miss = self._unapplied_pins(step, page)
            return f"钉子没用上：第 {'、'.join(map(str, miss))} 列（钉子不进指纹，重跑本页生效）" if miss else None
        now = book_dep_values(step, self.book)
        if now is not None and entry.book is not None and entry.book != now:
            diff = [f"{k} {entry.book.get(k)}→{now.get(k)}" for k in sorted(now)
                    if entry.book.get(k) != now.get(k)]
            return "册配置 " + "，".join(diff)
        pp_only_other_pages = False
        if entry.params_hash != ph and entry.param_parts is not None and entry.page_params is not None:
            # 只差按页字段（core/page_params.py），而本页的值跑时与现在相同：改的是别的页，本页不算参数变了，往下看别的原因
            from .page_params import fields_of
            now_parts = param_parts(self._params(step), step.spec.soft_params, step.spec.path_params)
            diff = {k for k in {*now_parts, *entry.param_parts} if now_parts.get(k) != entry.param_parts.get(k)}
            if diff and diff <= set(fields_of(step.spec.id)):
                if self._pp_token(step, page) == entry.page_params:
                    pp_only_other_pages = True
                else:
                    return "本页页级参数变了：" + "、".join(sorted(diff))
        if entry.params_hash != ph and not pp_only_other_pages:
            if entry.param_parts is not None:
                now_parts = param_parts(self._params(step), step.spec.soft_params, step.spec.path_params)
                diff = sorted(k for k in {*now_parts, *entry.param_parts}
                              if now_parts.get(k) != entry.param_parts.get(k))
                # 改名时封存过的字段（`seal_rename`）旧→新对得上，不是这一页过期的原因，不列（MJ 11-28：列出来易误读）
                sealed = (self._rename_marker().get("sealed") or {}).get(step.spec.id) or {}
                diff = [k for k in diff
                        if list(sealed.get(k) or ()) != [entry.param_parts.get(k), now_parts.get(k)]] or diff
                if diff:
                    return "参数变了：" + "、".join(diff)
            return "参数变了"
        if (entry.upstream or {}) != (ups or {}):
            return "上游产物变了"
        from .page_switch import token as _ps_token
        ps = _ps_token(self.book, step.spec.id, page)
        if ps != entry.page_switch:
            return f"页级开关变了：{entry.page_switch or '无'}→{ps or '无'}"
        cr = self._corpus_reason(step, entry, ph)
        if cr:
            return cr
        if now is not None and entry.book is None:
            return "代码或册配置变了（" + "/".join(sorted(now)) + "；旧条目没记册配置原值）"
        return "代码或版本变了"

    def _corpus_reason(self, step: Step, entry: ManifestEntry, ph: str) -> str | None:
        """读语料的步（`CORPUS_STEPS`）只因册的语料钉变了而过期 → 「语料钉变了：corpus 6→8（代码未变）」。

        新条目记着 `corpus`／`corpus_pin`，直接比；老条目没记，就拿记下的 `self_hash` 试：把指纹里的语料串换成
        钉子账里每个旧总号（以及「没钉」）的串重算，对上了＝代码、参数、册配置都没变，只是语料钉变了。
        分不出（代码也变了，或旧总号的清单找不到）返回 None，照旧报「代码或版本变了」。只报原因，不改过期判定。"""
        from .corpus_pin import CORPUS_STEPS, corpus_token, load_pins, step_pin_token
        if step.spec.id not in CORPUS_STEPS:
            return None
        try:
            tok_now = step_pin_token(step.spec.id, self.book) or ""
        except Exception:  # noqa: BLE001 —— 钉子账读不到只是说不清原因，不拦状态
            return None
        pin_now = getattr(self.book, "corpus", None) or 0
        name = lambda n: str(n) if n else "未钉"   # noqa: E731
        base = {k: v for k, v in _self_payload(step, self.book, ph).items() if k != "corpus"}
        same_self = lambda tok: bool(entry.self_hash) and _hash24({**base, "corpus": tok} if tok else base) == entry.self_hash  # noqa: E731
        if entry.corpus is not None:
            if entry.corpus == tok_now:
                return None
            old = name(entry.corpus_pin)
            if same_self(entry.corpus):
                return f"语料钉变了：corpus {old}→{name(pin_now)}（代码未变）"
            return f"代码或版本变了；语料钉也变了：corpus {old}→{name(pin_now)}"
        if not entry.self_hash:
            return None
        cands: list[tuple[int, str]] = [(0, "")]
        try:
            from .workspace import workspace_root
            ws = workspace_root()
            for r in load_pins(ws, getattr(self.book, "id", None) or ""):
                n = int(r["n"])
                if n == pin_now:
                    continue
                try:
                    cands.append((n, corpus_token(ws, n, getattr(self.book, "id", None))))
                except Exception:  # noqa: BLE001 —— 旧总号清单不在本机：这个候选跳过
                    continue
        except Exception:  # noqa: BLE001
            pass
        for n, tok in cands:
            if tok == tok_now:
                continue
            if same_self(tok):
                return f"语料钉变了：corpus {name(n)}→{name(pin_now)}（代码未变）"
        return None

    def _page_status_row(self, step: Step, pages: list[int],
                          upstream_fresh: dict[int, bool],
                          code_ok: bool = False) -> tuple[dict, dict[int, str]]:
        """算一个 Step（普通 Step 或闸）逐页状态，返回 (给 status() 用的行, {页: 状态} 供下游查过期)。

        `code_ok`（用户 2026-10-19 定「在跑它的那个版本下新鲜就行」）：只因「代码或版本变了」过期、
        且产物记着正式版 cv_version 的页，当新鲜往下传，另在行里记 `code_only` 页数与 `cv_versions`。
        册配置、参数、上游产物变、缺失、失败、显式失效照旧；老条目没记版本、版本带 +N／+dirty 的不放过。"""
        per_page: dict[int, dict] = {}
        counts = {FRESH: 0, STALE: 0, MISSING: 0, FAILED: 0, BLOCKED: 0}
        page_state: dict[int, str] = {}
        # 软参数漂移（`StepSpec.soft_params`）：只报数、不改状态。老条目没记 `soft`
        # （软化之前跑的）也算漂移——不知道当时对的是哪个库。
        soft_now = soft_values(step, self._params(step))
        n_drift = 0
        reasons: dict[str, int] = {}
        code_only = 0
        renamed = 0
        cv_versions: dict[str, int] = {}
        for pg in pages:
            st, entry = self.page_status(step, pg)
            if st == STALE and self.rename_only(step, pg, entry, code_ok):
                st = FRESH
                renamed += 1
            if (code_ok and st == STALE and entry is not None and not entry.invalidated
                    and _FORMAL_CV.match(entry.cv_version or "")
                    and self.stale_reason(step, pg, entry) == "代码或版本变了"):
                st = FRESH
                code_only += 1
                cv_versions[entry.cv_version] = cv_versions.get(entry.cv_version, 0) + 1
            upstream_stale = st == FRESH and not upstream_fresh.get(pg, True)
            if upstream_stale:
                st = STALE
            page_state[pg] = st
            counts[st] += 1
            drift = bool(soft_now and entry and entry.status == "ok"
                         and (entry.soft or {}) != soft_now)
            n_drift += drift
            reason = None
            if st == STALE:
                reason = "上游过期" if upstream_stale else self.stale_reason(step, pg, entry)
                if reason:
                    reasons[reason] = reasons.get(reason, 0) + 1
            per_page[pg] = {"status": st, "upstream_stale": upstream_stale, "drift": drift,
                            "reason": reason,
                            "ts": entry.ts if entry else None,
                            "elapsed": entry.elapsed if entry else None,
                            "error": entry.error if entry else None}
        row = {"counts": counts, "pages": per_page, "drift": n_drift, "stale_reasons": reasons}
        if renamed:
            row["rename_only"] = renamed          # 只因册改名改写了上游产物而过期、按新鲜算的页数
        if code_only:
            row["code_only"] = code_only
            row["cv_versions"] = cv_versions
        return row, page_state

    def status(self, pages: list[int] | None = None, steps: list[str] | None = None,
               code_ok: bool = False) -> dict:
        """每步每页的状态。**过期沿 DAG 向下传**：某页的任一直接上游不是 fresh，本步该页
        即使指纹还对得上也标 stale（`upstream_stale=True`）——上游一改，下游整链过期。

        闸（`step.spec.gate`）不出现在 `pipeline.steps` 里，但仍按它挂的那个 Step
        刚算完的新鲜度接着算一行，用闸自己的 `id`（如 `column_gate`）作 key——
        跟闸迁移前、它还是 pipeline 里一个独立节点时的 status 输出**同名同形**。

        DAG 传播必须按 `self._enabled(...)` 过滤后的列表遍历，不能用原始
        `self.pipeline.steps`：可选开关关掉的 step（如 `rare_candidates`）若
        manifest 里留着旧记录，指纹对不上当前代码/上游会判 stale；`run()`
        看开关是 false 根本不会去跑它，这条 stale 永远洗不掉。之前遍历未过滤
        列表时，这个 stale 会被记进 `seen`，沿 DAG 一路拖垮 `align_ref` 等
        以它为上游的下游 step——不管补跑多少次都好不了（2026-09-16 排查
        `test_route_snapshot` 不稳定时查出）。"""
        self._pcache = {}
        try:
            return self._status(pages, steps, code_ok)
        finally:
            self._pcache = None

    def _status(self, pages, steps, code_ok: bool) -> dict:
        pages = pages if pages is not None else self.book.resolve_pages("dev_set")
        steps, _ = self._default_steps(steps)
        out: dict[str, dict] = {}
        seen: dict[str, dict[int, str]] = {}
        for sid in self._enabled(self.pipeline.steps):  # 按拓扑序算，保证上游先有结果；
            step = STEPS[sid]                            # 书级开关关掉的 step 不进 seen，见下
            ups = [u for u in self._live_upstream(step) if u in seen]
            upstream_fresh = {pg: all(seen[u].get(pg) == FRESH for u in ups) for pg in pages}
            row, page_state = self._page_status_row(step, pages, upstream_fresh, code_ok)
            seen[sid] = page_state
            if sid in steps:
                gaps = self.optional_gaps(step, pages)
                if gaps:
                    row["optional_gaps"] = gaps
                out[sid] = row
            gate = self.pipeline.gate_of(sid)
            if gate:
                gate_step = STEPS[gate.id]
                gate_upstream_fresh = {pg: page_state.get(pg) == FRESH for pg in pages}
                grow, gpage_state = self._page_status_row(gate_step, pages, gate_upstream_fresh, code_ok)
                seen[gate.id] = gpage_state
                out[gate.id] = grow
        return {"book": self.book.id, "pipeline": self.pipeline.id, "layout": getattr(self.pipeline, "layout", None), "pages": pages, "steps": out}

    # ── 执行 ─────────────────────────────────────────────────────────
    def _run_one_step(self, step: Step, pages: list[int], report: RunReport,
                       force: bool, stop_on_error: bool, total: int, done: int,
                       jobs: int = 1) -> tuple[int, bool]:
        """`_run_one_step_pages` 外包一层：这一步跑批期间参数只构造一次（`_pcache` 与 `ctx._params_memo`
        同一个表）。参数构造时要对 glyph.db 算人裁、库指纹（seed_admit 每次约 0.1–0.3 s），原来逐页在
        指纹、落盘、run_page 里各现算一遍，vol06 seed_admit 一步主进程 600 多次（GUJI-647）。一步之内库不变，
        跑完就清，下一步照样现算。"""
        run_perf = getattr(self, "_perf", None)
        self._sp = run_perf.step(step.spec.id, len(pages), jobs) if run_perf is not None else None
        prev_step_id, self.ctx.step_id = self.ctx.step_id, step.spec.id   # `RunContext.LUMA_STEPS`：写了 ink 的册上认印读原样亮度
        try:
            if getattr(self, "_pcache", None) is not None:   # 已在 status() 之类的缓存范围里
                return self._run_one_step_pages(step, pages, report, force, stop_on_error, total, done, jobs)
            self._pcache = self.ctx._params_memo = {}
            try:
                return self._run_one_step_pages(step, pages, report, force, stop_on_error, total, done, jobs)
            finally:
                self._pcache = self.ctx._params_memo = None
        finally:
            self.ctx.step_id = prev_step_id
            if self._sp is not None:
                self._sp.finish()
            self._sp = None

    def _run_one_step_pages(self, step: Step, pages: list[int], report: RunReport,
                            force: bool, stop_on_error: bool, total: int, done: int,
                            jobs: int = 1) -> tuple[int, bool]:
        """跑一个 Step（普通 Step 或闸）逐页，返回 (新的 done 计数, 是否已 stop_on_error 中止)。

        `jobs > 1` 且这一步审过可并行（`StepSpec.parallel_safe` 或 `core/parallel.py` 的登记）
        时走页级并行（见 `_run_one_step_parallel`）；否则串行——没登记过的 Step 一律串行，
        登记本身就是「审查过、安全」的唯一凭证，`jobs` 参数不能替审查背书。"""
        from .corpus_pin import CORPUS_STEPS, require_pin_clean
        if (getattr(self.book, "corpus", None) and step.spec.id in CORPUS_STEPS
                and not getattr(self.book, "corpus_dev", False)):
            # 册钉了语料库、这步读语料：起跑前硬校验（corpus_dev 开发中的总号跳过）
            from .workspace import workspace_root
            require_pin_clean(workspace_root(), self.book.corpus, vol=self.book.id)
        if getattr(self.book, "model", None):
            # 册钉了模型总号、这步读模型：清单里的模型文件必须没动过（core/model_pack.py）
            from .model_pack import MODEL_STEPS, require_model_clean
            if step.spec.id in MODEL_STEPS:
                from .workspace import workspace_root
                require_model_clean(workspace_root(), self.book.model)
        # 书级代码（书仓 code/）：钉了 code: N 的册工作副本要与 k<N> 一致、cv 在 code.yaml 的段内（core/book_code.py）
        from .book_code import code_root, require_clean
        if getattr(self.book, "code", None) or code_root() is not None:
            require_clean(self.book)
        if getattr(self.book, "glyph_pin", None):
            # 册钉了有快照的字形库、这步读它：库文件必须是那一版建的（guji pipeline 起跑前会自动建）
            from .glyph_pin import reads_pinned_db, require_pinned_db
            if reads_pinned_db(self.ctx.params_for(step), self.book.glyph_pin):
                from .workspace import workspace_root
                require_pinned_db(workspace_root(), self.book.glyph_pin)
        for g in self.optional_gaps(step, pages):
            self.log(f"⚠️ {step.spec.id}：{'/'.join(g['switches'])} 开着，但 {g['producer']} 缺 "
                     f"{len(g['missing'])}/{len(pages)} 页（{_page_list(g['missing'])}）——"
                     f"这些页 {'/'.join(g['switches'])} 通道未生效。先跑 "
                     f"`--from {g['producer']} --to {g['producer']}`，本步随后会判过期重算")
        sp = getattr(self, "_sp", None)
        prepare = getattr(step, "prepare", None)
        if prepare is not None and pages:
            # 整步开跑前的整册准备（如 row_segment 自动配页），在主进程做一次，并行 worker 读它的结果
            t_prep = time.perf_counter()
            prepare(self.ctx, pages)
            if sp is not None:
                sp.add_overhead("prepare", time.perf_counter() - t_prep)
        if jobs > 1 and is_parallel_safe(step, self.ctx.params_for(step)):
            return self._run_one_step_parallel(step, pages, report, force, stop_on_error,
                                               total, done, jobs)
        sid = step.spec.id
        manifest = self.store.manifest(self.book.id, sid)
        self.log(f"== {sid} {step.spec.title}：{len(pages)} 页")
        for pg in pages:
            done += 1
            key = page_key(pg)
            t_chk = time.perf_counter()
            fp, ups, ph = self.fingerprint(step, pg)
            pct = int(done * 100 / max(total, 1))
            if fp is None and getattr(self, "_soft_gate", False):
                # 自动挂在 Step 后面的闸（用户没点名）：上游缺（私有产物目录没带齐、code_equiv／复现跑只拷了部分产物）
                # 就不跑、不写 failed 清单，只点名缺哪些——原来整批记失败，perf 里看着像闸挂了（12-05～12-07 近 72h
                # cut_gate 失败页 117，全在 `step cell_shrink` 复现跑里），而错误原因没存，没人知道缺的是什么
                msg = f"闸未跑，上游缺失: {self.missing_upstream(step, pg)}"
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 跳过（{msg}）")
                if sp is not None:
                    sp.page(pg, "skipped", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "skipped", error=msg))
                continue
            if fp is None:
                msg = f"上游缺失: {self.missing_upstream(step, pg)}"
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 阻塞（{msg}）")
                if sp is not None:
                    sp.page(pg, "failed", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "failed", error=msg))
                manifest.put(ManifestEntry(key=key, fingerprint="", params_hash=ph,
                                           upstream={}, code_rev=self._rev, **self._cv,
                                           status="failed", error=msg))
                if stop_on_error:
                    return done, True
                continue
            entry = manifest.get(key)
            fm = self.fp_match(step, pg, entry, fp) if (not force and entry and entry.status == "ok") else None
            if (fm is not None
                    and not entry.invalidated and self.store.exists(self.book.id, sid, key)
                    and not self.images_changed(step, pg, entry)
                    and not self._unapplied_pins(step, pg)):
                if fm == "legacy":
                    self._upgrade_entry(step, pg, entry, fp)     # 旧口径相符：就地改写成新口径（core/page_params.py）
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 新鲜，跳过")
                self._warn_skipped(step, pg, entry, report)
                if sp is not None:
                    sp.page(pg, "skipped", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "skipped"))
                continue
            t0 = time.time()
            ov = {"check": time.perf_counter() - t_chk}
            rec = _perf.PageRec()
            try:
                # 重跑前先把**这一页、这一步产出的图像类产物**的缓存删掉（2026-09-17）。
                # `ImageCache.materialize` 是「有就返回」，从不比对新旧：产物 JSON 重写了，
                # 缓存里的图块还是上一版代码切的。实锤 bxgb p4 c14 s1「巨」：cell_shrink
                # 产物 bbox 高 68.2（上横在框内），控制台 /api/cache 返回的图块却是
                # 59×61（少了上横那 9 行）——用户对着旧图裁了一整批「顶横被切」。
                # run_page 里的 cache.put 只覆盖它这次产出的键，被合并/删除的格位与
                # 惰性 render 的键都不会被覆盖，所以必须在跑之前按页前缀整体清掉。
                t_inv = time.perf_counter()
                for k in step.spec.produces:
                    if kind_of(k).storage == "image_cache":
                        self.ctx.cache.invalidate(self.book.id, k, key_prefix=key)
                ov["cache_invalidate"] = time.perf_counter() - t_inv
                up_images = self._upstream_images(step, key)
                t_run = time.perf_counter()
                with _perf.page_scope(rec):
                    products = step.run_page(self.ctx, pg)
                t_run = time.perf_counter() - t_run
                t_land = time.perf_counter()
                for k in products:
                    if k not in step.spec.produces:
                        raise ValueError(f"{sid} 产出了未声明的种类 {k!r}")
                    if kind_of(k).storage != "numeric":
                        raise ValueError(f"{sid} 把图像类 {k!r} 当 numeric 返回了")
                _, sha = self.store.write(self.book.id, sid, key, products)
                images = self._produced_images(step, key)
                self._stamp_cache(step, key, sha, images)
                elapsed = time.time() - t0
                manifest.put(ManifestEntry(key=key, fingerprint=fp, sha256=sha,
                                           params_hash=ph, upstream=ups or {},
                                           code_rev=self._rev, **self._cv, elapsed=round(elapsed, 3),
                                           self_hash=self.self_hash(step), **self._corpus_fields(step),
                                           page_switch=self._page_switch(step, pg),
                                           page_params=self._pp_token(step, pg),
                                           images=images, upstream_images=up_images,
                                           soft=soft_values(step, self.ctx.params_for(step)),
                                           param_parts=param_parts(self._params(step), step.spec.soft_params,
                                                                   step.spec.path_params),
                                           book=book_dep_values(step, self.book)))
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 完成 {elapsed:.2f}s")
                if sp is not None:
                    ov["land"] = time.perf_counter() - t_land
                    sp.page(pg, "ok", t_run, rec.to_dict(), ov)
                report.outcomes.append(PageOutcome(sid, pg, "ok", elapsed))
            except Exception as e:  # noqa: BLE001 —— 一页失败不拖垮整轮
                elapsed = time.time() - t0
                _trace_page_error(step, pg)
                err = f"{type(e).__name__}: {e}"
                if sp is not None:
                    sp.page(pg, "failed", elapsed, rec.to_dict(), ov)
                manifest.put(ManifestEntry(key=key, fingerprint=fp, params_hash=ph,
                                           upstream=ups or {}, code_rev=self._rev, **self._cv,
                                           elapsed=round(elapsed, 3), status="failed", error=err))
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 失败 {err}")
                report.outcomes.append(PageOutcome(sid, pg, "failed", elapsed, err))
                if stop_on_error:
                    return done, True
        return done, False

    def _run_one_step_parallel(self, step: Step, pages: list[int], report: RunReport,
                                force: bool, stop_on_error: bool, total: int, done: int,
                                jobs: int) -> tuple[int, bool]:
        """`_run_one_step` 的并行版：**计算在子进程、落盘在主进程**——子进程用主进程
        传来的册、管线、参数与产物/缓存根目录建一份独立 `RunContext`（不 pickle `self.ctx`，
        它拖带 `store`/`cache` 这类跨进程共享不安全的对象），只跑纯函数
        `step.run_page`；指纹判断、`store.write`、`manifest.put`、图像缓存失效
        全部留在主进程串行做，与 `_run_one_step` 落盘代码逐行同形，保证产物
        sha256 与串行跑法逐位一致（`scripts/parallel_border_detect.py` 已验证过
        这个拆法：单进程/多进程/`guji step` 三方 sha 对得上）。

        `stop_on_error` 在并行分支里只能是「整批提交完、发现失败就不再继续下一批
        page」的近似语义，不能像串行那样跑到哪页失败就精确停在那页——`jobs`
        张页是同时提交的，无法半路收回已经在跑的任务。"""
        sid = step.spec.id
        manifest = self.store.manifest(self.book.id, sid)
        jobs, why = effective_jobs(step, jobs, self.ctx.params_for(step))
        self.log(f"== {sid} {step.spec.title}：{len(pages)} 页（{jobs} 进程并行"
                 + (f"；{why}，进程数压到 {jobs}" if why else "") + "）")

        todo: list[int] = []
        fps: dict[int, tuple[str, dict, str]] = {}
        sp = getattr(self, "_sp", None)
        for pg in pages:
            done += 1
            key = page_key(pg)
            t_chk = time.perf_counter()
            fp, ups, ph = self.fingerprint(step, pg)
            pct = int(done * 100 / max(total, 1))
            if fp is None and getattr(self, "_soft_gate", False):
                # 自动挂在 Step 后面的闸（用户没点名）：上游缺（私有产物目录没带齐、code_equiv／复现跑只拷了部分产物）
                # 就不跑、不写 failed 清单，只点名缺哪些——原来整批记失败，perf 里看着像闸挂了（12-05～12-07 近 72h
                # cut_gate 失败页 117，全在 `step cell_shrink` 复现跑里），而错误原因没存，没人知道缺的是什么
                msg = f"闸未跑，上游缺失: {self.missing_upstream(step, pg)}"
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 跳过（{msg}）")
                if sp is not None:
                    sp.page(pg, "skipped", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "skipped", error=msg))
                continue
            if fp is None:
                msg = f"上游缺失: {self.missing_upstream(step, pg)}"
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 阻塞（{msg}）")
                if sp is not None:
                    sp.page(pg, "failed", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "failed", error=msg))
                manifest.put(ManifestEntry(key=key, fingerprint="", params_hash=ph,
                                           upstream={}, code_rev=self._rev, **self._cv,
                                           status="failed", error=msg))
                if stop_on_error:
                    return done, True
                continue
            entry = manifest.get(key)
            fm = self.fp_match(step, pg, entry, fp) if (not force and entry and entry.status == "ok") else None
            if (fm is not None
                    and not entry.invalidated and self.store.exists(self.book.id, sid, key)
                    and not self.images_changed(step, pg, entry)
                    and not self._unapplied_pins(step, pg)):
                if fm == "legacy":
                    self._upgrade_entry(step, pg, entry, fp)     # 旧口径相符：就地改写成新口径（core/page_params.py）
                self.log(f"[{done}/{total}] {pct}% {sid} p{pg}: 新鲜，跳过")
                self._warn_skipped(step, pg, entry, report)
                if sp is not None:
                    sp.page(pg, "skipped", overhead={"check": time.perf_counter() - t_chk})
                report.outcomes.append(PageOutcome(sid, pg, "skipped"))
                continue
            t_inv = time.perf_counter()
            for k in step.spec.produces:
                if kind_of(k).storage == "image_cache":
                    self.ctx.cache.invalidate(self.book.id, k, key_prefix=key)
            if sp is not None:
                sp.add_overhead("check", t_inv - t_chk)
                sp.add_overhead("cache_invalidate", time.perf_counter() - t_inv)
            fps[pg] = (fp, ups, ph)
            todo.append(pg)

        if not todo:
            return done, False

        from concurrent.futures import ProcessPoolExecutor, as_completed
        any_failed = False
        # `initializer`：重资源 Step（`glyph_match` 的字形库、`row_segment` 的
        # U-Net 权重等）在 worker **进程启动时**建一次 `RunContext`，之后这个
        # worker 处理的每一页都复用它——不是每页各自冷启动。`initializer` 只在
        # 进程刚起时跑一次，跟 worker 后续处理几页无关，工作量小的 Step（如
        # `border_detect`）多建这一次 ctx 也无害。
        # worker 要拿到和主进程**同一份**册、管线、参数与产物/缓存根目录：以前只传
        # id、在子进程里 `load_book`/`load_pipeline` 再建一个空参数的 ctx，CLI
        # `--params` 与管线 yaml 的 `params:` 全丢，指纹却按覆盖后的参数记（GUJI-580）。
        initargs = (self.book, self.pipeline, sid, dict(self.ctx.params),
                    self.store.root, self.ctx.cache.root, self.ctx.cache.limit_bytes,
                    worker_threads(jobs), multiprocessing.get_start_method() == "fork")
        # 页的次序：上一轮记过耗时的页按耗时从大到小先发，难页不压在最后一个 worker 上拖尾
        # （row_segment 超过 20 s 的难页占这一步 42% 的时间）。产物与次序无关：每页独立算、
        # 主进程按完成先后落盘，manifest 按页键存。
        todo = _longest_first(todo, manifest)

        def land(pg: int, products, err, elapsed: float, detail: dict | None = None) -> bool:
            """一页结果落盘（主进程串行），返回是否失败。与 `_run_one_step` 落盘逐行同形。"""
            t_land = time.perf_counter()
            failed = _land(pg, products, err, elapsed)
            if sp is not None:
                sp.page(pg, "failed" if failed else "ok", elapsed, detail,
                        {"land": time.perf_counter() - t_land})
            return failed

        def _land(pg: int, products, err, elapsed: float) -> bool:
            fp, ups, ph = fps[pg]
            key = page_key(pg)
            if err is not None:
                manifest.put(ManifestEntry(key=key, fingerprint=fp, params_hash=ph,
                                           upstream=ups or {}, code_rev=self._rev, **self._cv,
                                           elapsed=round(elapsed, 3), status="failed", error=err))
                self.log(f"{sid} p{pg}: 失败 {err}")
                report.outcomes.append(PageOutcome(sid, pg, "failed", elapsed, err))
                return True
            try:
                for k in products:
                    if k not in step.spec.produces:
                        raise ValueError(f"{sid} 产出了未声明的种类 {k!r}")
                    if kind_of(k).storage != "numeric":
                        raise ValueError(f"{sid} 把图像类 {k!r} 当 numeric 返回了")
                _, sha = self.store.write(self.book.id, sid, key, products)
                images = self._produced_images(step, key)
                self._stamp_cache(step, key, sha, images)
                manifest.put(ManifestEntry(key=key, fingerprint=fp, sha256=sha,
                                           params_hash=ph, upstream=ups or {},
                                           code_rev=self._rev, **self._cv, elapsed=round(elapsed, 3),
                                           self_hash=self.self_hash(step), **self._corpus_fields(step),
                                           page_switch=self._page_switch(step, pg),
                                           page_params=self._pp_token(step, pg),
                                           images=images, upstream_images=self._upstream_images(step, key),
                                           soft=soft_values(step, self.ctx.params_for(step)),
                                           param_parts=param_parts(self._params(step), step.spec.soft_params,
                                                                   step.spec.path_params),
                                           book=book_dep_values(step, self.book)))
                self.log(f"{sid} p{pg}: 完成 {elapsed:.2f}s")
                report.outcomes.append(PageOutcome(sid, pg, "ok", elapsed))
                return False
            except Exception as e:  # noqa: BLE001 —— 落盘校验失败也不拖垮整批
                err2 = f"{type(e).__name__}: {e}"
                manifest.put(ManifestEntry(key=key, fingerprint=fp, params_hash=ph,
                                           upstream=ups or {}, code_rev=self._rev, **self._cv,
                                           elapsed=round(elapsed, 3), status="failed", error=err2))
                self.log(f"{sid} p{pg}: 失败 {err2}")
                report.outcomes.append(PageOutcome(sid, pg, "failed", elapsed, err2))
                return True

        # 先在主进程跑一页「暖机」（登记了 `warm_first` 的步，如 seed_admit）：第一页会把证人索引、
        # 人裁匹配器、绑定表这些进程级缓存建好，之后 fork 出的 worker 写时复制直接共享，不再各建
        # 一份（每份几十秒、上 GB）。`gc.freeze()` 把这些对象挪出 GC 的视野，免得子进程一次全量 GC
        # 写遍几百万个对象头、把共享页全复制一遍。Windows 是 spawn，共享不到，只是第一页先跑。
        if warm_first(step) and len(todo) > 1:
            first, todo = todo[0], todo[1:]
            t0 = time.time()
            rec = _perf.PageRec()
            try:
                with _perf.page_scope(rec):
                    prods, err = step.run_page(self.ctx, first), None
            except Exception as e:  # noqa: BLE001
                _trace_page_error(step, first)
                prods, err = None, f"{type(e).__name__}: {e}"
            detail = rec.to_dict()
            detail["warm_first"] = True
            any_failed |= land(first, prods, err, time.time() - t0, detail)
            from .parallel import warm
            warm(step, self.ctx)
            import gc
            gc.collect()
            gc.freeze()
        try:
            # worker 被杀（多半是 OOM，`BrokenProcessPool`）：已落盘的页留着，没落的页减半进程数重来，
            # 到 1 就在主进程串行补完，不让整单作废（2026-12-22，史記 01 #30657、全唐文 001 #30599 两单）。
            # 产物与进程数无关（计算在子进程、落盘在主进程），只是慢一些；主进程照常写 perf／manifest。
            from concurrent.futures.process import BrokenProcessPool
            while todo:
                landed: set[int] = set()
                if jobs <= 1:
                    for pg in todo:
                        any_failed |= land(*_serial_page(step, self.ctx, pg))
                    break
                try:
                    with ProcessPoolExecutor(max_workers=jobs, initializer=_parallel_worker_init,
                                             initargs=initargs) as ex:
                        futs = {ex.submit(_parallel_worker, pg): pg for pg in todo}
                        for fut in as_completed(futs):
                            any_failed |= land(*fut.result())
                            landed.add(futs[fut])
                    break
                except BrokenProcessPool:
                    todo = [pg for pg in todo if pg not in landed]
                    new_jobs = max(1, jobs // 2)
                    self.log(f"⚠ {sid}：有 worker 进程被杀（多半是内存不够），已落盘 {len(landed)} 页；"
                             f"剩 {len(todo)} 页改用 {new_jobs} 进程重跑"
                             + ("（主进程串行）" if new_jobs == 1 else ""))
                    jobs = new_jobs
        finally:
            if warm_first(step):
                import gc
                gc.unfreeze()
        return done, any_failed and stop_on_error

    def run(self, steps: list[str] | None = None, pages: list[int] | None = None,
            force: bool = False, stop_on_error: bool = False, jobs: int = 1) -> RunReport:
        """按 `steps`（默认 pipeline 的 `steps:` 列表）逐个跑。

        **闸跟着它挂的 Step 自动跑**，不需要出现在 `steps` 里：`step.spec.gate`
        非空时，这个 Step 跑完当前这批页之后紧接着跑 `STEPS[gate.id]`——这就是
        「框架统一跑闸」，调用方（含 `steps=[...]` 显式点名到某个旧 Step id 的
        历史调用，如 `scripts/seg_harness.py` 的 `BOOTSTRAP_STEPS`）不用改。
        显式把闸的 id 也点在 `steps` 里仍然安全：闸第二次跑到时指纹已新鲜，
        直接跳过。

        `jobs > 1`：页级并行只对 `step.spec.parallel_safe=True` 的 Step 生效
        （见 `StepSpec.parallel_safe`），其余 Step 不受影响、照常串行——同一次
        `run()` 里几个 Step 的并行与否可以不一样，调用方不用分开调。闸目前都
        不是 `parallel_safe`（闸很快，见 `scripts/parallel_border_detect.py`
        的实测：<0.1s/页），跟 Step 本体一起传 `jobs` 也没有额外风险，只是
        闸内部判断到没标记会自动退回串行。
        """
        steps, _ = self._default_steps(steps)
        pages = pages if pages is not None else self.book.resolve_pages("dev_set")
        self._perf = None
        if _perf.enabled():
            self._perf = _perf.RunPerf(self.store.root, self.book.id, {
                "pipeline": self.pipeline.id, "layout": getattr(self.pipeline, "layout", None), "steps": list(steps), "n_pages": len(pages),
                "force": force, "jobs": jobs, "code_rev": self._rev,
                **{k: self._cv.get(k) for k in ("cv_version", "cv_commit", "cv_override")}})
        stopped = True
        try:
            report = self._run(steps, pages, force, stop_on_error, jobs)
            stopped = False
            return report
        finally:
            if self._perf is not None:
                self._perf.close(stopped=stopped)
                self.log(f"耗时记录：{self._perf.path}")
            self._perf = None

    def _run(self, steps: list[str], pages: list[int], force: bool, stop_on_error: bool,
             jobs: int) -> RunReport:
        report = RunReport(self.book.id, self.pipeline.id, list(steps), list(pages))
        gated_extra = [self.pipeline.gate_of(s).id for s in steps
                       if self.pipeline.gate_of(s) and self.pipeline.gate_of(s).id not in steps]
        total = len(pages) * (len(steps) + len(gated_extra))
        done = 0
        for sid in steps:
            step = STEPS[sid]
            done, stopped = self._run_one_step(step, pages, report, force, stop_on_error,
                                               total, done, jobs)
            if stopped:
                report.finished_at = time.time()
                return report
            gate = self.pipeline.gate_of(sid)
            if gate and gate.id not in steps:
                gate_step = STEPS[gate.id]
                self._soft_gate = True
                try:
                    done, stopped = self._run_one_step(gate_step, pages, report, force,
                                                        stop_on_error, total, done, jobs)
                finally:
                    self._soft_gate = False
                if stopped:
                    report.finished_at = time.time()
                    return report
        report.finished_at = time.time()
        c = report.counts()
        self.log("完成：" + "；".join(f"{s} ok {v['ok']} / 跳过 {v['skipped']} / 失败 {v['failed']}"
                                    for s, v in c.items()))
        self._log_volume_fold()
        self._report_dropped_rulings(report)
        return report

    def _report_dropped_rulings(self, report: RunReport) -> None:
        """收尾：本册有人裁被页表版本闸丢掉且没有别的行顶着 → 记进报告并打日志，不静默。读不了只提一句，不拦跑批。"""
        try:
            from .dropped_rulings import dropped_rulings
            from .workspace import feedback_root
            report.dropped_rulings, report.dropped_rulings_covered = dropped_rulings(self.book.id, feedback_root())
        except Exception as ex:  # noqa: BLE001
            self.log(f"  ⚠ [dropped_rulings] 查不了被页表闸丢掉的人裁：{type(ex).__name__}")
            return
        if report.dropped_rulings:
            head = "、".join(f"{d['key']} {d['shape'] or ''}".strip() for d in report.dropped_rulings[:8])
            self.log(f"  ⚠ [dropped_rulings] {len(report.dropped_rulings)} 条人裁被页表版本闸丢掉、没有生效："
                     f"{head}{'…' if len(report.dropped_rulings) > 8 else ''}"
                     f"（另 {report.dropped_rulings_covered} 条有别的行顶着）")

    def _log_volume_fold(self) -> None:
        """收尾：本进程读决定表时册名按数值认／拒认／没对应册的条数（`core.decision_rows.volume_fold_report`），有就报，不静默。
        只有读决定表的步（char_decide 等）跑过才有数；不进指纹。"""
        try:
            from .decision_rows import volume_fold_report
            rep = volume_fold_report()
        except Exception:  # noqa: BLE001
            return
        if rep.get("folded"):
            self.log("  ⚠ [册名按数值认] " + "；".join(f"{a}→{b} 共 {c[0]} 条（人裁/AI 裁 {c[1]}）" for (a, b), c in sorted(rep["folded"].items()))
                     + "。写入端册名与册 yaml 不一致，请 Web 改写入端、旧行另迁移")
        if rep.get("ambiguous"):
            self.log("  ⚠ [册名按数值认] 拒认（同书数值相等的册不止一个）：" + "；".join(f"{k} 共 {c[0]} 条（人裁/AI 裁 {c[1]}）" for k, c in sorted(rep["ambiguous"].items())))
        unk = {k: c for k, c in (rep.get("unknown") or {}).items() if c[1]}
        if unk:
            self.log("  ⚠ [册名对不上] 决定表里有人裁的册名在册 yaml 里找不到、没生效：" + "；".join(f"{k} 共 {c[1]} 条" for k, c in sorted(unk.items())))
        nh = rep.get("nonhuman_unfolded")
        if nh:
            self.log("  ⚠ [册名按数值认] 非人裁级（AI／machine／未确认读者票）册名位数不同、没认名只计数：" + "；".join(f"{a}→{b} {c[0]} 条" for (a, b), c in sorted(nh.items())))
        for st, title in (("held", "名单点名不换字（异体对等）"), ("u_key_mismatch", "u 现在不在这个格号上、不认名待审"), ("no_u", "没带 u 的旧册名人裁、不认名待审"),
                         ("migrated_twin", "旧名行已按 u 迁过、以迁后行为准不认名"),
                         ("rev_stamped", "网站票按身份账补页表 rev 放行（u 与格号对得上）"),
                         ("rev_moved", "网站票 u 已移格、跟着 u 走到现格再放行"),
                         ("rev_no_ledger", "网站票没有身份账、页表 rev 判据照旧不采信"),
                         ("rev_u_gone", "网站票的 u 在身份账现行版里查不到、不采信"),
                         ("rev_u_multi", "网站票的 u 在身份账现行版里落在多格、不采信"),
                         ("rev_excluded_page", "排除页（source_rev_compat_exclude_pages）上的无 rev 人裁、不补锚不采信"),
                         ("rev_excluded_moved", "排除页上 u 已不在票写的格号、不补锚不采信（要人看）"),
                         ("rev_no_u", "网站票没带 u、补不了页表 rev，被页表闸丢掉")):
            hd = rep.get(st)
            if hd:
                self.log(f"  ⚠ [册名按数值认] {title}：" + "；".join(f"{a}→{b} {c[0]} 条（{'、'.join(c[2][:5])}{'…' if len(c[2]) > 5 else ''}）" for (a, b), c in sorted(hd.items())))
        nv = rep.get("no_shape")
        if nv:
            self.log("  ⚠ [人裁读到没能用] 带字的 seg_defect 读者票没取到字、没生效：" + "；".join(f"{k} {c[0]} 条" for k, c in sorted(nv.items())))
        hv = rep.get("seg_char_held")
        if hv:
            self.log("  ⚠ [切分票带字不算] 切分档票带的字是机器字或与页面现字不同（默认候选），不落字、留待审：" + "；".join(
                f"{k} {c[0]} 条（{'、'.join(c[2][:5])}{'…' if len(c[2]) > 5 else ''}）" for k, c in sorted(hv.items())))


# worker 进程级状态——每个子进程一份，`_parallel_worker_init` 在进程启动时填好，
# 之后这个进程处理的每一页都复用，不重新 `load_book`/建 `RunContext`。
_worker_ctx: "RunContext | None" = None
_worker_step: "Step | None" = None


def _longest_first(pages: list[int], manifest) -> list[int]:
    """按上一轮 manifest 记的单页耗时降序；没记过的页排在最前（未知当难页）。"""
    def cost(pg: int) -> float:
        ent = manifest.get(page_key(pg))
        el = getattr(ent, "elapsed", None) if ent is not None else None
        return float("inf") if el is None else float(el)
    return sorted(pages, key=cost, reverse=True)


def _pin_threads(n: int, forked: bool = False) -> None:
    """worker 里给 torch／BLAS 定线程数（见 `core/parallel.worker_threads`）。
    已经 import 了的库调运行期接口；还没 import 的设环境变量，等它第一次建线程池时读。"""
    import os
    import sys
    if "torch" in sys.modules:
        # torch 是从主进程 fork 带过来的：主进程若已用过它的 OpenMP 线程池，子进程再开
        # 多线程会**卡死**（libgomp 不认 fork；2026-10-20 实测 1 线程正常、2/4 线程挂住）。
        # 只能 1 线程——同一卷积 1 线程与 4 线程结果逐位相同，只是慢。
        n = 1
        try:
            sys.modules["torch"].set_num_threads(1)
        except Exception:  # noqa: BLE001
            pass
    for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[var] = str(n)          # 给子进程里之后才加载的库
    from .parallel import set_blas_threads
    set_blas_threads(n)                   # 已从主进程带来的 numpy：变量不生效，调运行期接口
    # 已加载的 OpenMP 运行库也要压（2026-10-21）：seed_admit 的影子模型（`shadow_veto`，scikit-learn
    # HistGradientBoosting）predict 走 sklearn 自带的 libgomp，主进程暖机时按核数初始化，fork 出的 4 个
    # worker 各开 4 线程、16 线程抢 4 核，OpenMP 忙等把每页从几秒拖到约 700 s（vol09 实测）。变量对已
    # 初始化的运行库不生效，用 threadpoolctl（sklearn 的依赖）调 omp_set_num_threads。按样本并行，结果与线程数无关。
    # fork 出的 worker 里 OpenMP 只能 1 线程（2026-11-28 殿本 rough vol04 卡死 2 小时）：主进程暖机页已经用
    # sklearn 自带的 libgomp 跑过影子模型、建好了线程池，fork 后子进程里再开多线程的 GOMP_parallel 等不到
    # 那些线程，永远停在 libgomp 里（py-spy：TreePredictor.predict → GOMP_parallel，CPU 0%）。和上面 torch
    # 的情形是同一回事；核数多、jobs 少时 n≥2 才会撞上，所以有的机器复现不了。1 线程结果相同，只是慢。
    omp_n = 1 if forked else n
    try:
        from threadpoolctl import threadpool_limits
        threadpool_limits(limits=omp_n, user_api="openmp")
    except Exception:  # noqa: BLE001 —— 没装 sklearn 就没有 threadpoolctl，也就没有这个运行库
        pass
    # OpenCV 的线程数**不能**在 fork 出的子进程里改：主进程用过 cv2 的线程池后，子进程里
    # `cv2.setNumThreads` 要拆那个池，卡死在 pthread_cond_destroy（2026-10-20 实测两回：一回是
    # 这里自己调的，四个 worker 全挂；一回是 seed_admit 在 worker 里第一次 import
    # `clustering.cnn_candidates`，它模块顶层调 `setNumThreads(1)`，三个 worker 挂住）。
    # 所以 fork 出的 worker 里把它换成空函数——只管线程数、不影响结果；不管哪个模块什么时候
    # import 都不会再踩。spawn（Windows）出的子进程是全新的，不受影响，不动。
    if forked:
        try:
            import cv2
            cv2.setNumThreads = lambda _n: None
        except Exception:  # noqa: BLE001
            pass


def _parallel_worker_init(book: "BookSpec", pipeline: "Pipeline", step_id: str,
                          params: "dict[str, BaseModel]", store_root: Path,
                          cache_root: Path, cache_limit: int, threads: int = 0,
                          forked: bool = False) -> None:
    """`ProcessPoolExecutor(initializer=...)`：每个 worker 进程启动时跑一次。
    像 `glyph_match`（字形库）、`row_segment`（U-Net 权重）这类 Step 把重资源
    缓存在 `Step` 实例的 `self.<attr>` 上（进程内单例，见各 Step 源码），这里
    建的 `step` 实例正是后续 `run_page` 调用会用到的那个，一次初始化、整个
    worker 生命周期内的所有页都复用，不是每页各自冷启动。

    册、管线、已合并的参数（Step 默认 < 管线 yaml < 调用方覆盖）与产物/缓存根目录
    都由主进程原样传进来，worker 不再自己按 id 重新加载（GUJI-580：重新加载会丢
    `--params` 与管线参数，产物按缺省参数算、指纹却记覆盖后的参数）。"""
    global _worker_ctx, _worker_step
    if threads > 0:
        _pin_threads(threads, forked)
    from ..products.cache import ImageCache
    from ..products.store import ProductStore
    from . import model_override            # spawn 起的 worker 不继承主进程换过的模块属性
    model_override.activate(book)
    _worker_step = STEPS[step_id]
    _worker_ctx = RunContext(book, ProductStore(store_root), ImageCache(cache_root, cache_limit),
                             params, log=lambda s: None, pipeline=pipeline)
    _worker_ctx.step_id = step_id
    _worker_ctx._params_memo = {}         # worker 只跑这一步：参数每进程构造一次（同 `Engine._run_one_step`）


def _trace_page_error(step, page) -> None:
    """设了环境变量 GUJI_TRACE_PAGE_ERRORS=1 时，把一页失败的完整 traceback 打到 stderr（缺省不打，日志里只有一行错因）。"""
    if os.environ.get("GUJI_TRACE_PAGE_ERRORS"):
        import traceback
        print(f"--- {getattr(step, 'id', step)} p{page} traceback ---", file=sys.stderr)
        traceback.print_exc()


def _serial_page(step, ctx, page: int) -> tuple[int, dict | None, str | None, float, dict]:
    """worker 都被杀、降到 1 个进程时在主进程补跑一页：与 `_parallel_worker` 同形的返回值，交给同一个 `land`
    （同 `warm_first` 在主进程先跑的那一页）。"""
    t0 = time.time()
    rec = _perf.PageRec()
    try:
        with _perf.page_scope(rec):
            products = step.run_page(ctx, page)
        return page, products, None, time.time() - t0, rec.to_dict()
    except Exception as e:  # noqa: BLE001 —— 一页失败不拖垮整批
        _trace_page_error(step, page)
        return page, None, f"{type(e).__name__}: {e}", time.time() - t0, rec.to_dict()


def _parallel_worker(page: int) -> tuple[int, dict | None, str | None, float, dict]:
    """`_run_one_step_parallel` 的子进程体：用 `_parallel_worker_init` 建好的
    进程级 ctx/step，只算不写盘。模块级函数（不是方法）——`ProcessPoolExecutor`
    要能 pickle 它；实际状态在 `_worker_ctx`/`_worker_step`，不在参数里。"""
    t0 = time.time()
    rec = _perf.PageRec()                 # 子进程里的分段随结果带回主进程，由主进程写 perf 文件
    try:
        with _perf.page_scope(rec):
            products = _worker_step.run_page(_worker_ctx, page)
        return page, products, None, time.time() - t0, rec.to_dict()
    except Exception as e:  # noqa: BLE001 —— 一页失败不拖垮整批
        _trace_page_error(_worker_step, page)
        return page, None, f"{type(e).__name__}: {e}", time.time() - t0, rec.to_dict()
