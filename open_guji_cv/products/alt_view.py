"""row_segment `alt_cut`：下游怎么读「改用备选切法的列」（第 7 轮，史记）。

Step3 开了 `alt_cut` 时，一页的部分列多裁一套不带版式先验的格网（`PageCells.alt_columns`），
Step4／5a 照样给它们出字块与库匹配（`PageChars.alt_columns`、`PageMatch.alt_columns`，字块键带
`ALT_TAG`，见 `core.spec.alt_cell_key`）。`align_ref` 按列挑一种切法，把改用备选切法的列号记进
`PageAlignRef.alt_cols`。

**挑中之后**，下游读这一列一律读备选那份：格号（slot/sub）不变，字块键换成备选键，
Step3/4/5a 换成 `with_alt` 视图；Step5b（生僻字候选）、Step6（上下文定字）只对主切法跑过，
这些列丢掉。**没挑中**的备选列不进任何下游（不进准入、不进字形库、不进生僻字候选）。

这里只放两样：
- `AltView`：包一层 `RunContext`，给 align_ref 之后的 Step（seed_admit）用；
- `alt_cols_of(book, page)`／`resolve_patch_key(book, key)`：离线读者（字形库入库、人裁消费、
  审查页）按格号取字块时，先过这一道换键。

align_ref 之前的 Step（cell_shrink／glyph_match／rare_candidates）**不许**调这些——它们读的是
两套切法本身，换键会读错。

**挑列挪到准入之后**（`AlignRefParams.alt_select="admit"`，2026-11-04，史记第 9 轮，A22 评审过）：align_ref
不挑，只记候选列 `alt_cand` 和备选那份坐标对位 `alt_draft`；seed_admit 准入两遍（主切法一遍、候选列全换一遍），
逐列比后把定下的列记进 `PageAdmit.alt_cols`。所以离线读者先读 seed_admit 的 `alt_cols`，读不到再退回
align_ref 的（第 7、8 轮的包照样能读）。seed_admit 跑一页时用 `alt_override` 把这一页的列钉住，
`feedback.bindings` 等在准入里被调到的离线读者也按这一遍的列读。
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from ..core.decide_names import ADMIT_STEPS, final_page_dict
from ..core.spec import alt_tag
from .alt_id import AltCols, alt_cols_map, alt_ids_of, want_alt_id
from ..utils.cellkey import SUB_RE

_PATCH_KEY_RE = re.compile(r"^p(\d{4})c(\d{2,6})s(-?\d+)(" + SUB_RE + r")$")

#: 步开了 `alt_columns` 时备选列有自己产物的种类（产物对象带 `alt_columns`／`with_alt`）
ALT_OWN_KINDS = frozenset({"context_decision", "glyph_near", "glyph_candidate", "cell_traits", "glyph_analyzer",
                           "cell_state", "group_decision",
                           # 按需 3c（CV4 12-23，CV0 定转正条件之一）：不列在这里，备选列读到的是主切法同号 id 的记录（读错格，不报错）
                           "glyph_candidate_late", "glyph_final"})
#: 换成 `with_alt` 视图的产物种类
VIEW_KINDS = frozenset({"glyph_match", "char_index", "cells"})
#: 只对主切法跑过、改用备选切法的列要丢掉的产物种类
DROP_KINDS = frozenset({"rare_candidates", "context_decision"})
#: 第三步各小步（3b／3c／3d／收尾）的格 id 与主切法同号。2026-11-29 起它们开了步参数 `alt_columns`、这页跑过备选那遍时
#: （有备选记录，或 `alt_ran`）`view` 走 `with_alt`（`ALT_OWN_KINDS`）：备选列只读备选版，没有记录就是没有，不退回主切法同号 id。
#: **步没开 `alt_columns`（页上没备选版也没 `alt_ran`）时仍原样返回（不丢主切法的列）**——与加备选版之前一致，没开的书
#: 有 alt_cut 又开了这几步的（读到的是主切法同 id 记录）产物逐位不变；要改成丢列是改行为，另议（CV4 开关）。


#: seed_admit 准入一页时钉住的 (册 id, 页, 列)：`alt_cols_of`／`AltView` 对这一页一律用它
#: 第四项＝这一遍各列用哪一份备选（`alt_id`：一个串、`{列: alt_id}` 或 None＝a1；row_segment `alt_k` 一列多份时用）
_OVERRIDE: "ContextVar[tuple[str, int, frozenset, Any] | None]" = ContextVar("alt_cut_override", default=None)


@contextmanager
def alt_override(book: str, page: int, cols, alt_id=None):
    token = _OVERRIDE.set((book, page, frozenset(cols), alt_id))
    try:
        yield
    finally:
        _OVERRIDE.reset(token)


def _overridden(book: str, page: int):
    o = _OVERRIDE.get()
    return o[2] if o is not None and o[0] == book and o[1] == page else None


def _overridden_alt_id(book: str, page: int):
    """钉住的这一遍用哪一份备选（没钉或没给＝None，即 a1）。"""
    o = _OVERRIDE.get()
    return o[3] if o is not None and o[0] == book and o[1] == page else None


def merge_alt(res, draft, cols) -> None:
    """`cols` 这几列改用备选切法：坐标字、退回原因、冲突格换成 `draft`（`PageAlignRef` 或 `AltDraft`）那份，
    现役 `chars` 里这几列的字删掉（格号已不对应），列号记进 `alt_cols`。就地改 `res`。"""
    ch = set(cols)

    def _col(rid):
        try:
            return int(rid.split(":")[2])
        except (IndexError, ValueError):
            return None
    # 不分行参照（text）的草稿带备选那份的 8-gram 对位字（`AltDraft.chars`）；坐标对位的草稿没有，照旧只删
    res.chars = ([c for c in res.chars if c.col not in ch]
                 + [c for c in (getattr(draft, "chars", None) or []) if c.col in ch])
    res.coord = sorted([r for r in res.coord if r.col not in ch] + [r for r in draft.coord if r.col in ch],
                       key=lambda r: (r.col, r.slot, r.sub or ""))
    res.coord_cols = sorted({c for c in res.coord_cols if c not in ch} | {c for c in draft.coord_cols if c in ch})
    for col in ch:
        res.coord_fallback.pop(str(col), None)
        if str(col) in draft.coord_fallback:
            res.coord_fallback[str(col)] = draft.coord_fallback[str(col)]
    res.coord_conflict_ids = ([i for i in res.coord_conflict_ids if _col(i) not in ch]
                              + [i for i in draft.coord_conflict_ids if _col(i) in ch])
    res.alt_cols = sorted(ch)


def draft_for(ref, alt_id: str = "a1"):
    """align_ref 产物里 `alt_id` 那份的 (候选列, 备选坐标对位)：a1 是 `alt_cand`／`alt_draft`，a2 起在 `alt_more`；没有 → ([], None)。"""
    if alt_id == "a1":
        return list(getattr(ref, "alt_cand", None) or ()), getattr(ref, "alt_draft", None)
    more = (getattr(ref, "alt_more", None) or {}).get(alt_id)
    return (list(more.cand), more.draft) if more is not None else ([], None)


def with_alt_ref(ref, cols, alt_id=None):
    """align_ref 产物 → 候选列 `cols` 换成备选那份（`alt_select="admit"`）的副本；`cols` 空或没有草稿就原样。
    `alt_id`（一个串或 `{列: alt_id}`，缺省 a1）指各列用哪一份备选的草稿（一列多份备选 `alt_k`）；缺省时与单份备选逐一相同。"""
    if ref is None or not cols:
        return ref
    cols = sorted(cols)
    ids = sorted({want_alt_id(alt_id, c) for c in cols})
    if not any(draft_for(ref, i)[1] is not None for i in ids):
        return ref
    out = ref.model_copy(deep=True)
    done: list[int] = []
    for i in ids:
        cand, draft = draft_for(ref, i)
        if draft is None:
            continue
        use = [c for c in cols if want_alt_id(alt_id, c) == i and c in set(cand)]
        if use:
            merge_alt(out, draft, use)
            done += use
    out.alt_cols = sorted(done)
    return out


def alt_patch_key(key: str, cols, alt_id=None) -> str:
    """主切法字块键 → 这一页 `cols` 里的列换成备选键；别的键原样返回。`alt_id`（一个串或 `{列: alt_id}`，缺省 a1）
    指哪一份备选：a1 的键是 `…alt`，a2 起 `…alt2`、`…alt3`（`core.spec.alt_cell_key`）。"""
    if not cols:
        return key
    if alt_id is None:
        alt_id = alt_ids_of(cols)          # `alt_cols_of` 给的 AltCols 自带各列用哪一份（单份＝None，同旧）
    m = _PATCH_KEY_RE.match(key)
    if not m or int(m.group(2)) not in cols:
        return key
    return f"p{m.group(1)}c{m.group(2)}s{m.group(3)}{alt_tag(want_alt_id(alt_id, int(m.group(2))))}{m.group(4)}"


def _has_alt(obj: Any) -> bool:
    """产物里有备选版：有备选记录，或这页跑过备选那遍（`alt_ran`，备选记录可能因没有触发格而为空——此时备选列读到的也是
    「没有」，不能退回主切法同号 id 的记录）。步没开 `alt_columns` 的页两个都空，保持原样。"""
    return bool(getattr(obj, "alt_columns", None) or getattr(obj, "alt_ran", False))


def view(obj: Any, kind: str, cols, alt_id=None) -> Any:
    """产物 → 改用备选切法后的视图（`cols` 空就原样）。`alt_id`：各列用哪一份备选（缺省 a1）。"""
    if obj is None or not cols:
        return obj
    if kind in VIEW_KINDS and hasattr(obj, "with_alt"):
        return obj.with_alt(cols) if alt_id is None else obj.with_alt(cols, alt_id)
    if kind in ALT_OWN_KINDS and _has_alt(obj):
        return obj.with_alt(cols) if alt_id is None else obj.with_alt(cols, alt_id)            # 步开了 alt_columns：备选列有自己的产物（4b 裁决、第三步各小步）
    if kind in DROP_KINDS and hasattr(obj, "columns"):
        return obj.model_copy(update={"columns": [c for c in obj.columns if c.col not in cols]})
    return obj


class AltView:
    """`RunContext` 的包装：`product()` 给视图，`image()`／`materialize()` 换字块键。
    每页的 `alt_cols` 读这一页的 align_ref 产物（读不到当没有）。"""

    def __init__(self, ctx, inherit_rare: float | None = None):
        self._ctx = ctx
        self._cols: dict[int, frozenset] = {}
        #: `alt_inherit_rare` 开着时给 IoU 门槛（备选格框与主切法同号格重合 ≥ 它就继承 5-b 候选）；关＝None
        self._inherit = inherit_rare

    def alt_cols(self, page: int) -> frozenset:
        forced = _overridden(self._ctx.book.id, page) if hasattr(self._ctx, "book") else None
        if forced is not None:
            return forced
        got = self._cols.get(page)
        if got is None:
            try:
                ref = self._ctx.product("align_ref", page)
                got = frozenset(getattr(ref, "alt_cols", ()) or ())
            except Exception:                  # noqa: BLE001 —— 没有 align_ref 就是没换列
                got = frozenset()
            self._cols[page] = got
        return got

    def alt_id(self, page: int):
        """这一页各列用哪一份备选：准入／第三步备选那遍用 `alt_override` 钉的；没钉＝None（a1）。"""
        return _overridden_alt_id(self._ctx.book.id, page) if hasattr(self._ctx, "book") else None

    def product(self, kind_id: str, page: int) -> Any:
        obj = self._ctx.product(kind_id, page)
        if kind_id == "align_ref" and (getattr(obj, "alt_draft", None) is not None or getattr(obj, "alt_more", None)):
            return with_alt_ref(obj, self.alt_cols(page), self.alt_id(page))
        if kind_id in VIEW_KINDS or kind_id in DROP_KINDS or (kind_id in ALT_OWN_KINDS and _has_alt(obj)):
            cols = self.alt_cols(page)
            out = view(obj, kind_id, cols, self.alt_id(page))
            if self._inherit is not None and kind_id == "rare_candidates" and cols and obj is not None:
                from .alt_inherit import inherited_ids, rare_with_inherited
                try:
                    ids = inherited_ids(self._ctx.product("cells", page), self._ctx.product("glyph_match", page),
                                        self._inherit)
                except Exception:              # noqa: BLE001 —— 缺 cells／glyph_match 就当没有可继承的
                    ids = set()
                # 备选列的 5-b：主切法记录只留继承格（id 同号），其余格没有
                out = rare_with_inherited(obj, ids, cols) if ids else out
            return out
        return obj

    def _key(self, kind_id: str, key: str) -> str:
        if kind_id != "char_patch":
            return key
        m = _PATCH_KEY_RE.match(key)
        return alt_patch_key(key, self.alt_cols(int(m.group(1))), self.alt_id(int(m.group(1)))) if m else key

    def image(self, kind_id: str, key: str):
        return self._ctx.image(kind_id, self._key(kind_id, key))

    def materialize(self, kind_id: str, key: str):
        return self._ctx.materialize(kind_id, self._key(kind_id, key))

    def cache_stamp(self, kind_id: str, key: str):
        return self._ctx.cache_stamp(kind_id, self._key(kind_id, key))

    def __getattr__(self, name):
        return getattr(self._ctx, name)


def alt_cols_of(book: str, page: int, store=None) -> AltCols:
    """离线读：这一页改用备选切法的列——先读 seed_admit 产物的 `alt_cols`（`alt_select="admit"`），
    没有再读 align_ref 的（没有产物／没换列 → 空）。seed_admit 准入时 `alt_override` 钉住的页按钉的列。
    按产物文件的修改时间缓存（控制台这种长驻进程，重跑后读到的是新的）。"""
    from ..core.spec import page_key
    forced = _overridden(book, page)
    if forced is not None:
        oid = _overridden_alt_id(book, page)
        return AltCols(forced, {c: want_alt_id(oid, c) for c in forced}) if oid is not None else forced
    if store is None:
        from .store import ProductStore
        store = ProductStore()
    for step in (*ADMIT_STEPS, "align_ref"):         # 收尾步新旧名都认（char_decide 优先）
        try:
            path = store.path(book, step, page_key(page))
            mtime = path.stat().st_mtime_ns
        except (OSError, AttributeError):
            continue
        got = _read_cols(str(path), mtime, step)
        if got:
            return got
    return AltCols()


@lru_cache(maxsize=4096)
def _read_cols(path: str, _mtime: int, step: str = "align_ref") -> AltCols:
    import json
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return AltCols()
    if not isinstance(raw, dict):
        d = {}
    elif step in ADMIT_STEPS:
        d = final_page_dict(raw, strict=False)          # 页顶层键新旧都认
    else:
        d = raw.get(step, raw)
    m = alt_cols_map(d.get("alt_cols"))          # 旧形状 [列]（读作 a1）与新形状 {列: alt_id} 都认
    return AltCols(m.keys(), m)


def resolve_patch_key(book: str, key: str, store=None) -> str:
    """离线读者按格号取字块前过这一道：这一列改用了备选切法就换成备选键。"""
    m = _PATCH_KEY_RE.match(key)
    if not m:
        return key
    return alt_patch_key(key, alt_cols_of(book, int(m.group(1)), store))


def read_view(store, book: str, step_id: str, key: str, kind_id: str):
    """`store.read` 之后套上 alt_cut 视图（离线读 Step3/4/5a/5b/6 产物、要的是「挑中的那套切法」时用）。
    `key` 是页键 p0012；不是页键就原样。"""
    obj = store.read(book, step_id, key, kind_id)
    if obj is None or (kind_id not in VIEW_KINDS and kind_id not in DROP_KINDS):
        return obj
    m = re.match(r"^p(\d{4})$", key)
    if not m:
        return obj
    cols = alt_cols_of(book, int(m.group(1)), store)
    return view(obj, kind_id, cols, alt_ids_of(cols))
