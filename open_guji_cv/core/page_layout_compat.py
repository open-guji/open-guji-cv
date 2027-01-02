"""`page_layout` ⇄ 各步现有参数（第 2 步：旧写法翻译与编译，2027-01-02）。

- `from_params(params)`：已合并 `page_kinds` 的册配置 `params`（`page_kinds.fold_layer` 之后）里
  「点名某几页／某几列」的字段 → `page_layout` 原始写法 + 没翻的剩余 `params`。
- `compile_params(spec, pages)`：`page_layout` 逐页最终值 → 同一批字段（页号展开成升序整数）。

两头的字段表就是 `FIELDS`／`COL_FIELDS`／`COLS_STEPS`，一处登记。来回一遍逐页值不变
（`roundtrip_diff` 核；`scripts/page_layout_roundtrip.py` 扫全部书仓）。这些字段都在
`core/page_params.PAGE_PARAMS` 里按页进指纹，所以页号写法（"1-5" 还是 [1,…,5]）不影响指纹。

没翻的（照旧留在 params）：`expected_cols_pages` 五步不全或不一致的册（翻了会改某步的值，报在 notes 里）、
`no_ref`（放行参数，不是版面）、`layout_hints`、顶层 `column_grid`、`chars_per_line_pages`、`text_skip_pages`（第 2b 步）。
"""
from __future__ import annotations

import copy

from .page_layout import Spec, load_spec, resolve_page

#: (Step id, 参数名) → (page_layout 参数, 值)。值都是页号表。
FIELDS: dict[tuple[str, str], tuple[str, str]] = {
    ("border_detect_gate", "cover_pages"): ("class", "cover"),
    ("border_detect_gate", "body_pages"): ("class", "body"),
    ("border_detect_gate", "table_pages"): ("table", "on"),
    ("border_detect_gate", "juanti_pages"): ("juanti", "on"),
    ("border_detect_gate", "guanxian_pages"): ("guanxian", "on"),
    ("row_segment", "roster_pages"): ("roster", "on"),
    ("row_segment", "layout_off_pages"): ("layout_table", "off"),
    ("column_geometry", "juanshou_pages"): ("period_pull", "off"),
    ("border_detect", "column_grid_pages"): ("column_grid", "on"),
}
from .decide_names import ADMIT_STEP_ACTIVE as _ADMIT
FIELDS[(_ADMIT, "no_ref_pages")] = ("ref", "none")
#: 这些参数各自成段写（多半整册一段，如 "1-140": {ref: none}），不和页类、预设拼进逐页条目
_OWN_RANGE = ("ref",)
#: 按列字段 (Step id, 参数名) → 列级 col_kind 值（None＝值本身就是 {列: kind}）。
COL_FIELDS: dict[tuple[str, str], str | None] = {
    ("column_gate", "table_cols"): "table",
    ("row_segment", "roster_cols"): "roster",
    ("border_detect", "col_kind_pages"): None,
}
#: 按页列数：这五步要写同一张表（`shared_layout`）。五步都写了、逐页相同才翻成 `cols`。
COLS_STEPS: tuple[str, ...] = ("border_detect", "border_detect_gate", "column_geometry", "column_gate", "cut_gate")
COLS_FIELD = "expected_cols_pages"

#: 一页只能选一个预设；几样编译开关同开时，按这个次序挑一个当预设，其余写成参数。
_PRESET_OF = (("table", "table"), ("roster", "roster"), ("guanxian", "guanxian"), ("juanti", "juanti"),
              ("period_pull", "juanshou"))
_PRESET_BODY = {"table": {"table": "on"}, "roster": {"roster": "on"}, "guanxian": {"guanxian": "on"},
                "juanti": {"juanti": "on"}, "juanshou": {"period_pull": "off"}}


def _exp(v) -> list[int]:
    from .page_layout import expand
    return expand(v) if v not in (None, [], ()) else []


def _ranges(pages: list[int]) -> list[str]:
    out, i = [], 0
    while i < len(pages):
        j = i
        while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
            j += 1
        out.append(str(pages[i]) if i == j else f"{pages[i]}-{pages[j]}")
        i = j + 1
    return out


def from_params(params: dict | None, fill_cols: bool = False) -> tuple[dict, dict, list[str]]:
    """→ (`page_layout` 原始写法, 剩余 params, notes)。不改入参。"""
    rest = copy.deepcopy(params or {})
    per: dict[int, dict] = {}
    cols: dict[int, dict[int, str]] = {}
    notes: list[str] = []
    own: dict[str, dict[int, str]] = {}
    for (sid, fld), (key, val) in FIELDS.items():
        sp = rest.get(sid)
        if not isinstance(sp, dict) or sp.get(fld) in (None, [], ()):
            continue
        for p in _exp(sp.pop(fld)):
            if key in _OWN_RANGE:
                own.setdefault(key, {})[p] = val
            else:
                per.setdefault(p, {})[key] = val
    for (sid, fld), kind in COL_FIELDS.items():
        sp = rest.get(sid)
        if not isinstance(sp, dict) or not sp.get(fld):
            continue
        for pg, cs in dict(sp.pop(fld)).items():
            pg = int(pg)
            items = dict(cs).items() if kind is None else ((c, kind) for c in _exp(cs))
            for c, k in items:
                c = int(c)
                old = cols.setdefault(pg, {}).get(c)
                if old is not None and old != k:
                    raise ValueError(f"第 {pg} 页第 {c} 列同时是 {old} 和 {k}")
                cols[pg][c] = k
    tabs = {s: (rest.get(s) or {}).get(COLS_FIELD) for s in COLS_STEPS}
    if any(tabs.values()):
        norm = {s: ({int(k): int(v) for k, v in dict(t).items()} if t else None) for s, t in tabs.items()}
        have = {s: t for s, t in norm.items() if t}
        same = len({tuple(sorted(t.items())) for t in have.values()}) == 1
        if fill_cols and same and len(have) < len(COLS_STEPS):     # 只写在部分步：补成五步同值（迁移时明说才做）
            for s in COLS_STEPS:
                rest.setdefault(s, {})[COLS_FIELD] = dict(next(iter(have.values())))
            norm = {s: dict(next(iter(have.values()))) for s in COLS_STEPS}
        if all(t is not None for t in norm.values()) and len({tuple(sorted(t.items())) for t in norm.values()}) == 1:
            for s in COLS_STEPS:
                rest[s].pop(COLS_FIELD)
            for p, n in norm[COLS_STEPS[0]].items():
                per.setdefault(p, {})["cols"] = n
        else:
            have = [s for s, t in norm.items() if t]
            notes.append(f"expected_cols_pages 只写在 {'、'.join(have)}（或各步不同），没翻，照旧留在 params")
    for p, cmap in cols.items():
        per.setdefault(p, {})["columns"] = {str(c): {"col_kind": k} for c, k in sorted(cmap.items())}
    # 旧写法的表格页是整页跳过（没开表格三步）：翻成 table 预设时写明 cut: off，行为不变
    for e in per.values():
        if e.get("table") == "on":
            e["cut"] = "off"
    # 挑预设
    for p, e in per.items():
        for key, pre in _PRESET_OF:
            if key in e and e[key] == _PRESET_BODY[pre][key]:
                e.pop(key)
                e["preset"] = pre
                break
    # 相同条目的连续页并成区间（带 columns 的逐页写，读的人好核）
    groups: dict[str, list[int]] = {}
    keyed = {}
    for p in sorted(per):
        k = repr(sorted(per[p].items())) if "columns" not in per[p] else f"page:{p}"
        groups.setdefault(k, []).append(p)
        keyed[k] = per[p]
    pages_out = {}
    for k, ps in groups.items():
        for r in _ranges(ps):
            pages_out[r] = copy.deepcopy(keyed[k])
    pages_out = dict(sorted(pages_out.items(), key=lambda kv: int(kv[0].split("-")[0])))
    for key, pv in own.items():             # 自成段的参数：同值连续页一段（和逐页条目同区间就并进去）
        for val in sorted(set(pv.values())):
            for r in _ranges(sorted(p for p, v in pv.items() if v == val)):
                pages_out.setdefault(r, {})[key] = val
    pages_out = dict(sorted(pages_out.items(), key=lambda kv: (int(kv[0].split("-")[0]), -len(_exp(kv[0])))))
    for k, e in pages_out.items():          # 只有页类或只有预设的条目写成简写（"1": cover、"3-51": roster）
        if list(e) == ["class"] or list(e) == ["preset"]:
            pages_out[k] = next(iter(e.values()))
    for sid in [s for s, v in rest.items() if v == {}]:
        rest.pop(sid)
    return ({"pages": pages_out} if pages_out else {}), rest, notes


def compile_params(spec: Spec, pages: list[int] | None = None) -> dict[str, dict]:
    """`page_layout` → {Step id: {参数名: 值}}（只出非空字段）。`pages`：要编译的页；缺省＝条目点名的页。
    `default` 里写了编译开关（全册都开）时必须给 `pages`（册的全部页），否则报错。"""
    if pages is None:
        for ly in spec.layers:
            if ly.default:
                raise ValueError(f"{ly.name}.page_layout.default 写了参数，编译要给全册页号")
        pages = spec.pages_named()
    out: dict[str, dict] = {}

    def put(sid, fld, p, v=True):
        d = out.setdefault(sid, {}).setdefault(fld, [] if v is True else {})
        if v is True:
            d.append(p)
        else:
            d[p] = v

    for p in pages:
        r = resolve_page(spec, p)
        for (sid, fld), (key, val) in FIELDS.items():
            if key == "class":
                if r["class"] == val and r.explicit("class"):
                    put(sid, fld, p)
            elif r[key] == val:
                put(sid, fld, p)
        if r.explicit("cols") and r["cols"] is not None:
            for s in COLS_STEPS:
                put(s, COLS_FIELD, p, r["cols"])
        kinds = {c: cr["col_kind"] for c, cr in r.columns.items() if cr.explicit("col_kind") and cr["col_kind"]}
        for c, k in sorted(kinds.items()):
            if k == "table":
                out.setdefault("column_gate", {}).setdefault("table_cols", {}).setdefault(p, []).append(c)
            elif k == "roster":
                out.setdefault("row_segment", {}).setdefault("roster_cols", {}).setdefault(p, []).append(c)
            else:
                out.setdefault("border_detect", {}).setdefault("col_kind_pages", {}).setdefault(p, {})[c] = k
    return out


def _norm(sid, fld, v):
    if v in (None, [], (), {}):
        return None
    if (sid, fld) in FIELDS:
        return tuple(_exp(v))
    if (sid, fld) in COL_FIELDS:
        if COL_FIELDS[(sid, fld)] is None:
            return tuple(sorted((int(p), tuple(sorted((int(c), k) for c, k in dict(cs).items()))) for p, cs in dict(v).items() if cs))
        return tuple(sorted((int(p), tuple(_exp(cs))) for p, cs in dict(v).items() if cs))
    if fld == COLS_FIELD:
        return tuple(sorted((int(p), int(n)) for p, n in dict(v).items()))
    return v


def merge_compiled(rest: dict, compiled: dict) -> dict:
    out = copy.deepcopy(rest)
    for sid, kv in compiled.items():
        for fld, v in kv.items():
            if out.get(sid, {}).get(fld) not in (None, [], {}, ()):
                raise ValueError(f"params.{sid}.{fld} 两处都写了")
            out.setdefault(sid, {})[fld] = v
    return out


def roundtrip_diff(params: dict | None) -> tuple[list[str], list[str], dict]:
    """params → page_layout → params，逐字段比（页号展开后）。→ (差异, notes, page_layout 原始写法)。"""
    layout, rest, notes = from_params(params)
    spec = load_spec([("册", layout)])
    back = merge_compiled(rest, compile_params(spec))
    diffs = []
    keys = {(s, f) for s, kv in (params or {}).items() if isinstance(kv, dict) for f in kv} | \
           {(s, f) for s, kv in back.items() if isinstance(kv, dict) for f in kv}
    for sid, fld in sorted(keys):
        a = _norm(sid, fld, ((params or {}).get(sid) or {}).get(fld))
        b = _norm(sid, fld, (back.get(sid) or {}).get(fld))
        if a != b:
            diffs.append(f"{sid}.{fld}: {a!r} → {b!r}")
    return diffs, notes, layout


# ---------------------------------------------------------------- 自由版式 layout_hints（第 2b 步）

_LH_PAGE = ("splits", "tree", "align")


def from_layout_hints(raw) -> dict[int, dict]:
    """`layout_hints` → {页: page_layout 条目}（逐页，已按原来的区间规则叠好）。"""
    from ..utils.layout_hints import parse_layout_hints
    out = {}
    for p, h in parse_layout_hints(raw).items():
        e: dict = {}
        if h.type == "skip":
            e["cut"] = "off"
        if isinstance(h.cols, int):
            e["cols"] = h.cols
        if isinstance(h.pitch, (int, float)):
            e["pitch"] = h.pitch
        for k in _LH_PAGE:
            v = getattr(h, k)
            if v is not None:
                e[k] = copy.deepcopy(v)
        n = max(len(h.blocks), len(h.cols) if isinstance(h.cols, list) else 0,
                len(h.pitch) if isinstance(h.pitch, list) else 0)
        blocks = []
        for i in range(n):
            b: dict = {}
            bh = h.blocks[i] if i < len(h.blocks) else None
            if bh is not None and bh.box is not None:
                b["box"] = list(bh.box)
            c = bh.cols if bh is not None and bh.cols else (h.cols[i] if isinstance(h.cols, list) and i < len(h.cols) else None)
            if c:
                b["cols"] = c
            pt = bh.pitch if bh is not None and bh.pitch else (h.pitch[i] if isinstance(h.pitch, list) and i < len(h.pitch) else None)
            if pt:
                b["pitch"] = pt
            if bh is not None:
                if bh.kind == "skip":
                    b["kind"] = "skip"
                if bh.ruled:
                    b["ruled"] = "irregular"
                if bh.fmt:
                    b["fmt"] = bh.fmt
            blocks.append(b)
        if blocks:
            e["blocks"] = blocks
        out[p] = e
    return out


def compile_layout_hints(spec: Spec, pages: list[int]) -> dict:
    """page_layout → `layout_hints`（逐页单页键）。只出有自由版式内容的页。"""
    out = {}
    for p in pages:
        r = resolve_page(spec, p)
        e: dict = {}
        if r.explicit("cut") and r.cut == "off":
            e["type"] = "skip"
        if r.explicit("cols") and r["cols"] is not None:
            e["cols"] = r["cols"]
        if r.explicit("pitch") and r["pitch"] is not None:
            e["pitch"] = r["pitch"]
        for k in _LH_PAGE:
            if r.explicit(k) and r[k] is not None:
                e[k] = copy.deepcopy(r[k])
        if r.blocks:
            bl = []
            for b in r.blocks:
                d: dict = {}
                if b.explicit("box") and b["box"] is not None:
                    d["box"] = list(b["box"])
                for k in ("cols", "pitch"):
                    if b[k] is not None and b.source.get(k) != r.source.get(k):
                        d[k] = b[k]
                if b.cut == "off" and b.source.get("cut") != r.source.get("cut"):
                    d["kind"] = "skip"
                if b["ruled"] == "irregular":
                    d["ruled"] = True
                if b["fmt"] in ("plain", "mixed"):
                    d["fmt"] = b["fmt"]
                bl.append(d)
            e["blocks"] = bl
        if e:
            out[p] = e
    return out


def layout_hints_diff(raw) -> list[str]:
    """layout_hints → page_layout → layout_hints，逐页比行为（各块列数、列距、类型、界栏、格式、对齐组，
    页类型、分栏、版面树、是否人圈块）。"""
    from ..utils.layout_hints import parse_layout_hints
    a = parse_layout_hints(raw)
    per = from_layout_hints(raw)
    layout = {"pages": {str(p): e for p, e in per.items()}}
    b = parse_layout_hints(compile_layout_hints(load_spec([("册", layout)]), sorted(per)))
    return _hints_diff(a, b)


def _hint_sig(h, n):
    return (h.type, h.splits, h.tree, h.align, h.manual_blocks, ([x.box for x in h.blocks] if h.manual_blocks else None),
            [(h.cols_for(i), h.pitch_for(i), h.kind_for(i), h.ruled_for(i), h.fmt_for(i), h.align_for(i)) for i in range(n)])


def _hints_diff(a: dict, b: dict) -> list[str]:
    diffs = []
    for p in sorted(set(a) | set(b)):
        ha, hb = a.get(p), b.get(p)
        if ha is None or hb is None:
            diffs.append(f"第 {p} 页：一边没有")
            continue
        n = max(len(ha.blocks), len(hb.blocks), 8)
        fa, fb = _hint_sig(ha, n), _hint_sig(hb, n)
        if fa != fb:
            diffs.append(f"第 {p} 页：{fa} → {fb}")
    return diffs


def effective_diff(a: dict, b: dict) -> list[str]:
    """两份合并后的册字典在版面上行为是否相同：各步参数（页号展开后逐字段）、版式、layout_hints（逐页）、按页字数。"""
    from ..utils.layout_hints import parse_layout_hints
    out = []
    pa, pb = a.get("params") or {}, b.get("params") or {}
    for sid, fld in sorted({(s, f) for p in (pa, pb) for s, kv in p.items() if isinstance(kv, dict) for f in kv}):
        x, y = _norm(sid, fld, (pa.get(sid) or {}).get(fld)), _norm(sid, fld, (pb.get(sid) or {}).get(fld))
        if x != y:
            out.append(f"params.{sid}.{fld}: {x!r} → {y!r}")
    if (a.get("layout") or None) != (b.get("layout") or None):
        out.append(f"layout: {a.get('layout')!r} → {b.get('layout')!r}")
    out += [f"layout_hints {x}" for x in _hints_diff(parse_layout_hints(a.get("layout_hints")),
                                                     parse_layout_hints(b.get("layout_hints")))]
    ca = {p: n for k, n in (a.get("chars_per_line_pages") or {}).items() for p in _exp(k)}
    cb = {p: n for k, n in (b.get("chars_per_line_pages") or {}).items() for p in _exp(k)}
    if ca != cb:
        out.append("chars_per_line_pages 不同")
    return out


# ---------------------------------------------------------------- 册级字段（Book 上按页的）

def from_book_fields(raw: dict) -> dict[int, dict]:
    """册 yaml 顶层按页字段 → {页: 条目}。现只有 `chars_per_line_pages` → `rows`。
    顶层 `column_grid: true`、`expected_cols`、`chars_per_line` 是全册值，第 3 步接进 `page_layout.default`。"""
    out: dict[int, dict] = {}
    for k, v in dict(raw.get("chars_per_line_pages") or {}).items():
        for p in _exp(k):
            out.setdefault(p, {})["rows"] = int(v)
    return out


def compile_book_fields(spec: Spec, pages: list[int]) -> dict:
    cpl = {}
    for p in pages:
        r = resolve_page(spec, p)
        if r.explicit("rows") and isinstance(r["rows"], int):
            cpl[p] = r["rows"]
    return {"chars_per_line_pages": cpl} if cpl else {}


# ---------------------------------------------------------------- 接入加载（第 3 步）

#: 编译开关与会编译成参数的键：第 3 步只在页条目里认，写在 `default` 报错（全册页号此时还不知道）。
_COMPILED_KEYS = frozenset({k for k, _ in FIELDS.values()} | {"cols", "rows", "pitch", "columns", "blocks",
                                                               "splits", "tree", "align", "cut", "box"})
_FREE_LAYOUTS = frozenset({"free"})


def _is_free(d: dict) -> bool:
    return d.get("layout") in _FREE_LAYOUTS or d.get("pipeline") == "keben_free"


def fold_page_layout(d: dict, raws: list[tuple[str, object]]) -> dict:
    """合好的册字典 `d` ＋ 各层原样的 `page_layout`（低 → 高）→ 把编译出的字段并进 `d`（返回新字典）。

    旧写法不改写：`d` 里已有的字段原样留着；新写法编译出的同一字段，逐页值与旧的相同才放行，不同报错。
    有格网版式：页类／编译开关 → `params` 各字段，`cols` → 五步 `expected_cols_pages`，`rows` → `chars_per_line_pages`，
    `blocks` 等自由版式参数报错（第 6 步再接）。自由版式：`cols`、`pitch`、`blocks`、`splits`、`tree`、`align`、
    `cut: off`、`box` → `layout_hints`。`page_layout` 本身留在 `d` 里给读口看，不进任何 Step 参数，不进指纹。"""
    raws = [(n, r) for n, r in raws if r]
    if not raws:
        return d
    spec = load_spec(raws)
    for ly in spec.layers:
        if ly.pages and ly.name not in ("册 yaml", "运行覆盖"):
            raise ValueError(f"{ly.name}.page_layout.pages：页号只能写在册 yaml（或运行覆盖）里；书层、组层只写 presets、default")
        bad = sorted(set(ly.default) & _COMPILED_KEYS)
        if bad:
            raise ValueError(f"{ly.name}.page_layout.default：{'、'.join(bad)} 会编译成按页参数，现在只能写在 pages 里")
    pages = spec.pages_named()
    out = copy.deepcopy(d)
    free = _is_free(out)
    if free:
        comp = compile_params(spec, pages)
        for sid in COLS_STEPS:
            comp.get(sid, {}).pop(COLS_FIELD, None)
        comp = {s: kv for s, kv in comp.items() if kv}
        lh = compile_layout_hints(spec, pages)
        if lh:
            old = out.get("layout_hints") or {}
            if old:
                from ..utils.layout_hints import parse_layout_hints
                olds = parse_layout_hints(old)
                both = sorted(set(olds) & set(lh))
                if both:
                    raise ValueError(f"第 {both[0]} 页 layout_hints 和 page_layout 都写了；一页只写一处")
            out["layout_hints"] = {**{str(k): v for k, v in old.items()}, **{str(p): v for p, v in lh.items()}}
    else:
        for p in pages:
            r = resolve_page(spec, p)
            if r.blocks or any(r.explicit(k) and r[k] is not None for k in ("pitch", "splits", "tree", "align", "box")):
                raise ValueError(f"第 {p} 页 page_layout 写了分块类参数，有格网版式第 6 步才接；自由版式才认")
        comp = compile_params(spec, pages)
        tcut = {p: resolve_page(spec, p).cut for p in pages if resolve_page(spec, p)["table"] == "on"}
        if tcut:
            on = sorted(p for p, c in tcut.items() if c == "on")
            off = sorted(p for p, c in tcut.items() if c == "off")
            old_tab = set(_exp(((out.get("params") or {}).get("border_detect_gate") or {}).get("table_pages")))
            if on and (off or old_tab - set(on)):
                other = off or sorted(old_tab - set(on))
                raise ValueError(f"表格页一册里要么都切、要么都不切：第 {on[0]} 页切、第 {other[0]} 页不切（表格三步按册开）")
            if on:
                lay = out.get("layout")
                if lay not in (None, "grid", "grid_table"):
                    raise ValueError(f"第 {on[0]} 页按表格切（table 预设），要有格网版式；这册是 {lay}")
                out["layout"] = "grid_table"           # 表格三步（定格、格内切字、认字后定读序）随版式一起开
        bf = compile_book_fields(spec, pages)
        if bf:
            old = {int(k): int(v) for k, v in dict(out.get("chars_per_line_pages") or {}).items()}
            for p, v in bf["chars_per_line_pages"].items():
                if p in old and old[p] != v:
                    raise ValueError(f"第 {p} 页每列字数 chars_per_line_pages 写 {old[p]}、page_layout 写 {v}")
                old[p] = v
            out["chars_per_line_pages"] = dict(sorted(old.items()))
    params = out.get("params") or {}
    for sid, kv in comp.items():
        for fld, v in kv.items():
            cur = (params.get(sid) or {}).get(fld)
            if cur in (None, [], {}, ()):
                params.setdefault(sid, {})[fld] = v
                continue
            a, b = _norm(sid, fld, cur), _norm(sid, fld, v)
            merged = _union(sid, fld, cur, v)
            if merged is None:
                raise ValueError(f"params.{sid}.{fld}：旧写法与 page_layout 同页值不同（{a} / {b}）")
            params[sid][fld] = merged
    out["params"] = params
    out["page_layout_layers"] = [[n, copy.deepcopy(r)] for n, r in raws]     # 给读口（BookSpec.page_layout_at）；不进指纹
    return out


def _union(sid, fld, cur, new):
    """同一字段新旧都写：页号表取并集；按页表逐页合并，同页值不同 → None。"""
    if (sid, fld) in FIELDS:
        return sorted(set(_exp(cur)) | set(_exp(new)))
    a = {int(k): v for k, v in dict(cur).items()}
    for k, v in dict(new).items():
        k = int(k)
        if k in a:
            va = _norm(sid, fld, {k: a[k]})
            vb = _norm(sid, fld, {k: v})
            if va != vb:
                return None
        a[k] = v
    return dict(sorted(a.items()))


def effective_spec(d: dict, raws: list[tuple[str, object]]) -> Spec:
    """给读口（`guji-cv book show --page`）：合好的册字典 `d` 里旧写法能翻的都翻成一层「生效（旧写法）」，
    再叠各层原样的 page_layout（新写法编译出的同一批值会再写一遍，来源标到写它的层）。"""
    layout, _, _ = from_params(d.get("params") or {})
    pages = dict(layout.get("pages") or {})
    extra = {}
    if d.get("layout_hints") and _is_free(d):
        extra = from_layout_hints(d["layout_hints"])
    for p, e in from_book_fields(d).items():
        extra.setdefault(p, {}).update(e)
    for p, e in extra.items():
        pages[str(p)] = {**(pages.get(str(p)) or {}), **e}
    base = [("生效（旧写法）", {"pages": pages})] if pages else []
    return load_spec(base + [(n, r) for n, r in raws if r])


def rewrite_layer(raw: dict, fill_cols: bool = False) -> dict:
    """一册 yaml 的旧写法 → page_layout（能翻的都翻；没翻的原样留下）。guji-cv book migrate 用。"""
    from .page_kinds import KIND_PARAM, fold_layer
    from .page_layout import expand
    folded = fold_layer("册", raw)
    layout, rest, _ = from_params(folded.get("params") or {}, fill_cols=fill_cols)
    out = {k: v for k, v in raw.items() if k not in ("page_kinds", "params", "layout_hints", "chars_per_line_pages")}
    pk_back = {}
    for kind, (sid, fld) in KIND_PARAM.items():       # 没翻的页型（no_ref）照旧写回 page_kinds
        if fld in (rest.get(sid) or {}):
            pk_back[kind] = rest[sid].pop(fld)
            if not rest[sid]:
                rest.pop(sid)
    if pk_back:
        out["page_kinds"] = pk_back
    if rest:
        out["params"] = rest
    pages = dict(layout.get("pages") or {})
    extra = {}
    if raw.get("layout_hints"):
        extra = from_layout_hints(raw["layout_hints"])
    for p, e in from_book_fields(raw).items():
        extra.setdefault(p, {}).update(e)
    for p, e in extra.items():
        hit = [k for k in pages if p in expand(k)]
        if hit:                                      # 和 page_kinds 翻出的条目撞页：单页条目叠上去（窄的盖宽的）
            pages[str(p)] = {**(pages.get(str(p)) or {}), **e}
        else:
            pages[str(p)] = e
    if pages:
        out["page_layout"] = {"pages": pages}
    return out


def write_migrated(text: str, new: dict) -> str:
    """把改写结果 `new`（`rewrite_layer` 之后再加 legacy_params_hash、cv_version 的整份字典）写回册 yaml 原文：
    用 ruamel 往返读写，没动的键（连同注释、排版）照旧；删掉的旧写法键去掉，新键加在末尾。"""
    import io
    from ruamel.yaml import YAML
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    data = y.load(text)

    def sync(dst, src):
        for k in [k for k in dst if k not in src]:
            del dst[k]
        for k, v in src.items():
            if k in dst and isinstance(v, dict) and hasattr(dst[k], "items") and k != "page_layout":
                sync(dst[k], v)
            elif k not in dst or _plain(dst[k]) != v:
                dst[k] = v
    sync(data, new)
    buf = io.StringIO()
    y.dump(data, buf)
    return buf.getvalue()


def _plain(v):
    import json
    return json.loads(json.dumps(v, default=str))


# ---------------------------------------------------------------- 旧写法只许迁移时读（2027-01-02 用户定：旧代码删掉）

#: 迁移（`guji-cv book migrate`）读改写前的册配置时设这个环境变量；别的时候读到旧写法一律报错
ALLOW_OLD_ENV = "GUJI_ALLOW_OLD_PAGE_SYNTAX"


def old_page_syntax_in(layer) -> list[str]:
    """一层配置里 page_layout 之前的页级写法（空值不算）：page_kinds、layout_hints、chars_per_line_pages，
    以及 params 里手写的按页字段（cover_pages、roster_pages、table_cols、expected_cols_pages…）。"""
    if not isinstance(layer, dict):
        return []
    out = [k for k in ("page_kinds", "layout_hints", "chars_per_line_pages") if layer.get(k) not in (None, {}, [])]
    params = layer.get("params") if isinstance(layer.get("params"), dict) else {}
    keys = set(FIELDS) | set(COL_FIELDS) | {(s, COLS_FIELD) for s in COLS_STEPS}
    for sid, kv in params.items():
        if isinstance(kv, dict):
            out += [f"params.{sid}.{f}" for f in kv if (sid, f) in keys and kv[f] not in (None, [], {}, ())]
    return out


def reject_old_page_syntax(where: str, layer) -> None:
    import os
    old = old_page_syntax_in(layer)
    if not old or os.environ.get(ALLOW_OLD_ENV) == "1":
        return
    raise ValueError(f"{where} 还在用 page_layout 之前的页级写法 {'、'.join(old)}；这版 cv 只认 page_layout"
                     f"（guji-cv book migrate <册> 干跑看改写，--apply 真写；说明见 cv doc/参考/页面分类page_layout.md）")



def kinds_of_layer(layer) -> dict:
    """一层册配置原文（单个册 yaml 的字典，不合别的层）→ 页型表 `{cover|table|roster|…: [页…], table_cols: {页: [列…]}…}`，
    同 `BookSpec.page_kinds` 的形状。page_layout 与旧写法都认（迁移过渡期 manager 直接读 yaml 原文的地方用）；
    只认内置预设，册里用了书层自定义预设的请改读合并后的 `BookSpec.page_kinds`。"""
    from .page_kinds import COL_KINDS, fold_layer, kinds_from_params, table_cols_from_params
    if not isinstance(layer, dict):
        return {}
    params = copy.deepcopy(fold_layer("册", {k: v for k, v in layer.items() if k != "page_layout"}).get("params") or {})
    if layer.get("page_layout"):
        comp = compile_params(load_spec([("册 yaml", layer["page_layout"])]))
        for sid, kv in comp.items():
            for fld, v in kv.items():
                params.setdefault(sid, {})[fld] = v
    out = kinds_from_params(params)
    for kind in COL_KINDS:
        cols = table_cols_from_params(params, kind)
        if cols:
            out[kind] = cols
    return out
