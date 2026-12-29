"""页级开关表（2026-12-17，CV0，GUJI-792「按页定点重放」）：缺省关的新行为只在检测器点名的页上开。

## 为什么

用户 12-17 定：重放不整册重跑，按页定点重放。新行为（如切分线的护笔、短格重试）缺省开会改这一步的代码指纹，
整册从这一步起全过期；可真正受影响的只是少数页。`code_equiv` 只许登记「逐字节相同」，不能拿来盖住真改了产物的代码。
所以新行为一律**缺省关**落地（关着时与旧版逐字节同，照常登记 `code_equiv`），再由本表**按页开**：

- 表里列出的页，这一步跑时参数叠上表里的值；指纹多一个按页 token（同 `engine.ref_profile_token`），只有这些页过期。
- 没列的页参数、指纹逐位不变，照旧新鲜；下游只在上游产物 sha 真变了的页上连锁。

组层照写缺省关（整套一套配置）；按页开是检测器的结论，不是手开算法。哪一册以后整册重跑，就把行为改成组层缺省开、删掉本表。

## 写法

书配置（组／书层／册）写 `page_switches: <corpus 下相对路径>`（同 `row_segment.page_map_pins`，各书一份）。
表是 jsonl，一行一条，由检测器生成（不手写）::

    {"book": "13", "step": "row_segment", "pages": [33, 89], "set": {"short_cell_retry": true}, "why": "T4 检测器 v1"}

- `book`：册 id（同 `page_pins.jsonl`），只取本册的行；`pages` 可写 `[33, "40-45"]`，或单写 `page`。
- `set`：这一步参数模型里**已有**的字段 → 值；同页同步多行按出现顺序叠加。字段不认识或值过不了参数校验 → 跑这页时报错。
  退役键（`core/retired_params.py`）例外：值和固定值不同也只提示、忽略（书配置各层仍然报错）。
- `why`：给人看的来由，不进指纹。

配了文件却读不到 → 报错（不悄悄当空表）。没配 → 空表，一切同旧。

## 指纹与新鲜度

- 按页 token 是本页本步 `set` 合并后的 JSON，进 `Engine.fingerprint`（不进 `self_hash`、`params_hash`、`book_deps`）。
- 条目另记 `ManifestEntry.page_switch`（不进指纹），`stale_reason` 据此报「页级开关变了」，不报「代码或版本变了」，
  manager `ops/pack_purity` 不当混版本；格级复用（`core/reuse.py`）见 token 变了不复用。
"""
from __future__ import annotations

import functools
import json
import logging
from pathlib import Path
from typing import Callable

_log = logging.getLogger(__name__)


def _expand(pages) -> list[int]:
    out: list[int] = []
    for p in pages if isinstance(pages, (list, tuple)) else [pages]:
        s = str(p).strip()
        if "-" in s:
            a, b = s.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(s))
    return out


def table_path(rel: str, ws: Path | None = None) -> Path:
    """`page_switches` 写的相对路径 → corpus 下的文件。"""
    from .workspace import corpus_dir
    p = Path(rel)
    if p.is_absolute():
        return p
    d = corpus_dir(ws)
    if d is None:
        raise FileNotFoundError(f"page_switches: {rel}：没有工作区（设 GUJI_WORKSPACE），读不到 corpus 下的页级开关表")
    return d / rel


def load(rel: str | None, book_id: str, ws: Path | None = None) -> dict[str, dict[int, dict]]:
    """读页级开关表里本册的行 → `{步: {页: {字段: 值}}}`。`rel` 空 → 空表。"""
    if not rel:
        return {}
    p = table_path(str(rel), ws)
    if not p.is_file():
        raise FileNotFoundError(f"书配置写了 page_switches: {rel}，但 {p} 不存在（先由检测器生成，或 guji db pull）")
    out: dict[str, dict[int, dict]] = {}
    for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError as e:
            raise ValueError(f"{p} 第 {ln} 行不是 JSON：{e}") from None
        if str(r.get("book")) != str(book_id):
            continue
        step, kv = r.get("step"), r.get("set")
        if not step or not isinstance(kv, dict) or not kv:
            raise ValueError(f"{p} 第 {ln} 行要有 step 和非空 set：{line[:120]}")
        from .retired_params import check_layer
        old: list = []
        kv = (check_layer({str(step): kv}, f"{p.name} 第 {ln} 行", mismatched=old) or {}).get(str(step)) or {}
        for key, v, fixed, since in old:     # 旧行原样留着（旧版 cv 重放要用），本版忽略并说清哪几页会和旧版不同
            _log.warning("%s 第 %d 行：%s=%r 从 cv %s 起已退役，忽略，按固定值 %r 跑（册 %s 页 %s）",
                         p.name, ln, key, v, since, fixed, book_id, r.get("pages", r.get("page")))
        if not kv:          # 只写了退役键：这行没有要叠的参数了
            continue
        pages = r.get("pages", r.get("page"))
        if pages in (None, [], ""):
            raise ValueError(f"{p} 第 {ln} 行没有 pages")
        by = out.setdefault(str(step), {})
        for pg in _expand(pages):
            by.setdefault(pg, {}).update(kv)
    return out


def overrides(book, step_id: str, page: int) -> dict | None:
    """本册本步本页要叠的参数；没有 → None。"""
    table = getattr(book, "page_switches", None) or {}
    return (table.get(step_id) or {}).get(int(page)) or None


def token(book, step_id: str, page: int) -> str | None:
    """按页进指纹的 token；没列的页 None（不写键，指纹逐位不变）。"""
    ov = overrides(book, step_id, page)
    return json.dumps(ov, sort_keys=True, ensure_ascii=False) if ov else None


def apply(params, ov: dict, step_id: str, page: int):
    """把 `ov` 叠到参数模型上（过一遍参数校验）。字段不认识 → ValueError。"""
    fields = type(params).model_fields
    bad = sorted(k for k in ov if k not in fields)
    if bad:
        raise ValueError(f"页级开关表 {step_id} p{page}：参数里没有 {', '.join(bad)}")
    d = params.model_dump()
    d.update(ov)
    return type(params).model_validate(d)


def page_view(run_page: Callable) -> Callable:
    """包一层 `run_page`：本页本步列在页级开关表里时，跑这一页期间 `ctx.params_for(本步)` 返回叠过的参数，跑完换回。
    没列的页原样调用（不多算一次参数）。包在注册处（同 `step._cpl_page_view`），不改各步代码、不动代码指纹。"""

    @functools.wraps(run_page)
    def wrapped(self, ctx, page, *a, **kw):
        ov = overrides(getattr(ctx, "book", None), self.spec.id, page)
        if not ov:
            return run_page(self, ctx, page, *a, **kw)
        base = ctx.params_for(self)
        held = getattr(ctx, "_page_params", None)
        ctx._page_params = {**(held or {}), self.spec.id: apply(base, ov, self.spec.id, page)}
        try:
            return run_page(self, ctx, page, *a, **kw)
        finally:
            ctx._page_params = held
    wrapped._page_switch_view = True  # type: ignore[attr-defined]
    return wrapped
