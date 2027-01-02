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


def from_params(params: dict | None) -> tuple[dict, dict, list[str]]:
    """→ (`page_layout` 原始写法, 剩余 params, notes)。不改入参。"""
    rest = copy.deepcopy(params or {})
    per: dict[int, dict] = {}
    cols: dict[int, dict[int, str]] = {}
    notes: list[str] = []
    for (sid, fld), (key, val) in FIELDS.items():
        sp = rest.get(sid)
        if not isinstance(sp, dict) or sp.get(fld) in (None, [], ()):
            continue
        for p in _exp(sp.pop(fld)):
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
    diffs = []
    for p in sorted(set(a) | set(b)):
        ha, hb = a.get(p), b.get(p)
        if ha is None or hb is None:
            diffs.append(f"第 {p} 页：一边没有")
            continue
        n = max(len(ha.blocks), len(hb.blocks), 8)
        fa = (ha.type, ha.splits, ha.tree, ha.align, ha.manual_blocks, ([x.box for x in ha.blocks] if ha.manual_blocks else None),
              [(ha.cols_for(i), ha.pitch_for(i), ha.kind_for(i), ha.ruled_for(i), ha.fmt_for(i), ha.align_for(i)) for i in range(n)])
        fb = (hb.type, hb.splits, hb.tree, hb.align, hb.manual_blocks, ([x.box for x in hb.blocks] if hb.manual_blocks else None),
              [(hb.cols_for(i), hb.pitch_for(i), hb.kind_for(i), hb.ruled_for(i), hb.fmt_for(i), hb.align_for(i)) for i in range(n)])
        if fa != fb:
            diffs.append(f"第 {p} 页：{fa} → {fb}")
    return diffs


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
