"""页面分类与版面参数叠加 `page_layout`（第 1 步：规格与解析，2027-01-02，用户 01-01 定）。

设计：「古籍页面分类与版面参数叠加设计」https://claude.ai/artifact/G4keajj21Ri7va25NuTz2e ，
改造计划：https://claude.ai/artifact/56uiJ93numosBbzhBLTgmw 。

## 两层分类 + 参数

- **第一层 页类 `class`**：cover（书衣、封面、衬页、封底）、label（书签）、colophon（牌记、书名页）、
  body（有外框、框内是内容；按正文出字）、custom（有内容但不属以上，取代旧的 uncertain）。
- **第二层 预设 `preset`**（只在 body 下）：一组参数的缺省值，不带别的逻辑。default＝什么都不预设。
  通用预设见 `PRESETS`；书可以在 `page_layout.presets` 里再定义（可 `extends` 别的预设）。
- **参数**：见 `PARAMS`。页、块、列都能逐项覆盖，像 CSS 样式栈。

## 写法（册配置，组层／书层／册层都能写）

    page_layout:
      presets:
        jianzi: {extends: default, fmt: mixed, cols: 10, rows: 13, note: {big_min_w: 0.6}}
      default: {frame: single, banxin: by_parity, cols: 8}
      pages:
        "1-2":    {class: cover}
        "30":     {blocks: [{cols: 3, preset: toc}, {cols: 7, preset: roster}]}
        "54-112": {preset: jianzi}
        "112":    {columns: {"1-5": {col_kind: table}}}

`pages` 这个名字已被「只跑哪几页」占了，所以整段叫 `page_layout`。

## 叠加规则

一页的最终值按下面的顺序一项一项叠，后叠的盖前面的（映射逐项合并，单值和列表整个替换，
列表可写 `{"+": [...], "-": [...]}` 增减）：

1. 代码缺省（`class: body`、`preset: default`）；
2. 各配置层的 `default`，从低层到高层；
3. 各层 `pages` 里命中本页的条目：先按层（低层先），同层里区间宽的先、窄的后，同宽按书写顺序。

每一条（`default` 或一个页条目）内部：先套它选的预设，再套它直接写的参数。预设像 class，直接写的像行内样式。
窄的条目不管写的是预设还是参数，都盖住宽条目的同名项；没写的项照旧继承。条目写 `preset: default`
只是把「选的预设」这一项改回 default，不清掉已经叠上来的值。

块（`blocks`）继承页，列（`columns`）继承块（没有块时继承页）。块列表整个替换，不跨条目逐块合并。

每一项都记来源（哪一层、哪一条、预设还是直接写），`source` 里给 `--effective` 一类读口用。
`explicit()` 告诉你某项是不是有人写过（还是代码缺省）：页类没人写＝交给自动页型判。

本模块在 core，只放数据与纯函数，不 import steps，不进任何 Step 的 `code_deps`。第 1 步只做解析，
还没有接进 `book_config`，对任何产物、指纹零影响。
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable

#: 第一层页类。
CLASSES: tuple[str, ...] = ("cover", "label", "colophon", "body", "custom")
#: 不按正文出字的页类（`cut` 缺省 off）。custom 缺省也不切，人给了参数、写 `cut: on` 才切。
NO_CUT_CLASSES = frozenset({"cover", "label", "colophon", "custom"})

#: 保留键（不是版面参数）。
_STRUCT_KEYS = ("class", "preset", "blocks", "columns")


def _enum(*vals) -> Callable[[Any], Any]:
    def check(v):
        if v not in vals:
            raise ValueError(f"只认 {'、'.join(map(str, vals))}，不认 {v!r}")
        return v
    return check


def _int_pos(v):
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise ValueError(f"要正整数，不是 {v!r}")
    return v


def _num_pos(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        raise ValueError(f"要正数，不是 {v!r}")
    return v


def _rows(v):
    if v == "variable":
        return v
    return _int_pos(v)


def _frac(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 2:
        raise ValueError(f"要 (0, 2] 之间的列宽比例，不是 {v!r}")
    return v


def _box(v):
    if not (isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
        raise ValueError(f"要四个坐标 [x0, y0, x1, y1]（原图像素、左上原点），不是 {v!r}")
    return list(v)


def _any(v):
    return v


def _marks(v):
    if not isinstance(v, dict):
        raise ValueError(f"要 {{作用: 符号}} 映射，如 {{group_start: ○}}，不是 {v!r}")
    for k, s in v.items():
        if s is not None and not isinstance(s, (str, list)):
            raise ValueError(f"marks.{k}：符号要写字符串或字符串列表，不是 {s!r}")
    return dict(v)


#: 参数登记：名字 → (校验, 说明)。映射型参数（`note`、`marks`）逐项合并，其余整个替换。
PARAMS: dict[str, tuple[Callable[[Any], Any], str]] = {
    # 框
    "frame": (_enum("none", "single", "double", "single_thick", "double_thick"), "外框"),
    "banxin": (_enum("left", "right", "none", "by_parity"), "版心在哪边；by_parity＝按页码奇偶"),
    "box": (_box, "文字区 [x0, y0, x1, y1]，原图像素、左上原点"),
    # 分块
    "splits": (_any, "分栏的大约 y（同 layout_hints.splits）"),
    "tree": (_any, "版面树（同 layout_hints.tree）"),
    "align": (_any, "共用一套列线的块组（同 layout_hints.align）"),
    # 网格
    "cols": (_int_pos, "列数"),
    "pitch": (_num_pos, "列距（px）"),
    "ruled": (_enum("none", "lines", "grid", "partial", "irregular"), "界栏：无、界行、网格、局部、不规律（列宽不齐、常几列合一列；同 layout_hints 块的 ruled: true）"),
    "rows": (_rows, "每列字位数；variable＝不定"),
    "tiers": (_int_pos, "上下分几层（栏）"),
    # 内容
    "fmt": (_enum("plain", "mixed", "auto"), "只有大字，还是大字夹双行小注；auto＝自动判"),
    "note": (_any, "小注参数 {big_min_w: 列宽比例, max_len: 字数}"),
    "marks": (_marks, "本书特殊符号及作用，如 {group_start: ○, item_start: 一}"),
    "taitou": (_enum("on", "off"), "抬头、敬空"),
    # 处理
    "col_kind": (_enum("body", "banxin", "table", "roster"), "这一列是什么（列级）"),
    "cut": (_enum("on", "off"), "切不切、出不出字"),
    "layout_table": (_enum("on", "off"), "用不用逐页格位表"),
    "period_pull": (_enum("on", "off"), "列宽偏离书级周期先验时回拉（卷首题名页 off）"),
    "ref": (_enum("auto", "none"), "这页有没有参校本可对（none＝无参校本：定字不走上下文、字组通道）"),
    # 编译开关：现有各步认的「一类页」，由预设设上；一页可以同时开几样（如官衔页又走职名分支）
    "table": (_enum("on", "off"), "按表格切（第一步定格、格内切字）"),
    "roster": (_enum("on", "off"), "走职名页分支（不定字数）"),
    "juanti": (_enum("on", "off"), "卷题页：有版框只 1–2 列有字"),
    "guanxian": (_enum("on", "off"), "校官衔名页：无版框，列窗按墨带"),
    "column_grid": (_enum("on", "off"), "列网格模式：等距细界行、整页逐槽验线"),
}
_NOTE_KEYS = {"big_min_w": _frac, "max_len": _int_pos}
_MAP_PARAMS = frozenset({"note", "marks"})

#: 通用预设（第二层）。值只是参数的缺省；编译成各步参数的是其中的编译开关（table、roster、juanti…），见 `page_layout_compat`。
PRESETS: dict[str, dict] = {
    "default": {},
    "blank": {"cut": "off"},
    "roster": {"rows": "variable", "roster": "on"},
    "toc": {},
    "table": {"ruled": "grid", "table": "on"},
    "edict": {"taitou": "on"},
    "juanshou": {"period_pull": "off"},
    "juanti": {"juanti": "on"},
    "guanxian": {"frame": "none", "guanxian": "on"},
}

_CODE_DEFAULT = {"class": "body", "preset": "default"}


class PageLayoutError(ValueError):
    """`page_layout` 写错（键名、取值、页号、预设名、预设循环）。"""


# ---------------------------------------------------------------- 校验

def _check_note(v, where):
    if not isinstance(v, dict):
        raise PageLayoutError(f"{where}.note：要映射 {{big_min_w, max_len}}，不是 {v!r}")
    for k, x in v.items():
        if k not in _NOTE_KEYS:
            raise PageLayoutError(f"{where}.note：不认 {k!r}，只认 {'、'.join(_NOTE_KEYS)}")
        if x is not None:
            try:
                _NOTE_KEYS[k](x)
            except ValueError as e:
                raise PageLayoutError(f"{where}.note.{k}：{e}") from None


def _is_list_op(v) -> bool:
    return isinstance(v, dict) and set(v) and set(v) <= {"+", "-"}


def check_params(d: dict, where: str, *, allow: tuple[str, ...] = ()) -> dict:
    """一条参数（预设体、default、页条目、块、列）里的键与值。`allow` 是本处额外认的结构键。返回浅拷贝。"""
    if d is None:
        return {}
    if not isinstance(d, dict):
        raise PageLayoutError(f"{where}：要写成映射，不是 {d!r}")
    for k, v in d.items():
        k = str(k)
        if k in allow:
            continue
        if k not in PARAMS:
            raise PageLayoutError(f"{where}：不认参数 {k!r}；版面参数只认 {'、'.join(PARAMS)}")
        if v is None:                       # 显式写 null＝清掉上层的值，回到「没写」
            continue
        if k == "note":
            _check_note(v, where)
            continue
        if _is_list_op(v):
            continue
        try:
            PARAMS[k][0](v)
        except ValueError as e:
            raise PageLayoutError(f"{where}.{k}：{e}") from None
    return dict(d)


def _check_entry(d, where: str, preset_names) -> dict:
    if isinstance(d, str):                  # "1-3": cover ＝ {class: cover}；"5-9": roster ＝ {preset: roster}（页类名优先）
        d = {"class": d} if d in CLASSES or d not in preset_names else {"preset": d}
    d = check_params(d, where, allow=_STRUCT_KEYS)
    cls = d.get("class")
    if cls is not None and cls not in CLASSES:
        raise PageLayoutError(f"{where}.class：页类只认 {'、'.join(CLASSES)}，不认 {cls!r}")
    pre = d.get("preset")
    if pre is not None and pre not in preset_names:
        raise PageLayoutError(f"{where}.preset：没有预设 {pre!r}；现有 {'、'.join(sorted(preset_names))}")
    if "blocks" in d and d["blocks"] is not None:
        if not isinstance(d["blocks"], list):
            raise PageLayoutError(f"{where}.blocks：要写成列表")
        d["blocks"] = [_check_block(b, f"{where}.blocks[{i}]", preset_names) for i, b in enumerate(d["blocks"])]
    if "columns" in d and d["columns"] is not None:
        d["columns"] = _check_columns(d["columns"], f"{where}.columns", preset_names)
    return d


def _check_block(b, where, preset_names) -> dict:
    b = check_params(b, where, allow=("preset", "kind", "columns"))
    if b.get("kind") not in (None, "text", "skip"):
        raise PageLayoutError(f"{where}.kind：只认 text、skip")
    if b.get("preset") is not None and b["preset"] not in preset_names:
        raise PageLayoutError(f"{where}.preset：没有预设 {b['preset']!r}")
    if "columns" in b and b["columns"] is not None:
        b["columns"] = _check_columns(b["columns"], f"{where}.columns", preset_names)
    return b


def _check_columns(c, where, preset_names) -> dict:
    if not isinstance(c, dict):
        raise PageLayoutError(f"{where}：要写成 {{列号: 参数}}，如 {{\"1-5\": {{col_kind: table}}}}")
    out = {}
    for expr, v in c.items():
        try:
            expand(expr)
        except ValueError as e:
            raise PageLayoutError(f"{where}：列号 {expr!r} 写错：{e}") from None
        if isinstance(v, str):              # "1-5": table ＝ {col_kind: table}
            v = {"col_kind": v}
        v = check_params(v, f"{where}.{expr}", allow=("preset",))
        if v.get("preset") is not None and v["preset"] not in preset_names:
            raise PageLayoutError(f"{where}.{expr}.preset：没有预设 {v['preset']!r}")
        out[expr] = v
    return out


def expand(expr) -> list[int]:
    """页号或列号表达式 → 升序去重整数表。整数、"10-380"、"3,9,12-15"，或它们的列表。"""
    from .book import _expand_pages
    items = expr if isinstance(expr, (list, tuple)) else [expr]
    if any(isinstance(x, bool) for x in items):
        raise ValueError(f"不是页号：{expr!r}")
    got = _expand_pages(list(items))
    if any(p < 1 for p in got):
        raise ValueError(f"从 1 起：{expr!r}")
    return sorted(set(got))


# ---------------------------------------------------------------- 规格

@dataclass
class Layer:
    """一层配置（组／书／册／运行覆盖）里的 `page_layout`，已校验。"""
    name: str
    presets: dict[str, dict] = field(default_factory=dict)
    default: dict = field(default_factory=dict)
    pages: list[tuple[str, list[int], dict]] = field(default_factory=list)   # (原表达式, 页号表, 条目)


def load_layer(raw, name: str = "册", preset_names=None) -> Layer:
    """yaml 的 `page_layout:` → `Layer`。`preset_names`：下层已定义的预设名（本层可以引用）。"""
    if not raw:
        return Layer(name)
    if not isinstance(raw, dict):
        raise PageLayoutError(f"{name}.page_layout：要写成映射 {{presets, default, pages}}")
    bad = set(map(str, raw)) - {"presets", "default", "pages"}
    if bad:
        raise PageLayoutError(f"{name}.page_layout：不认 {'、'.join(sorted(bad))}，只认 presets、default、pages")
    names = set(PRESETS) | set(preset_names or ())
    presets_raw = raw.get("presets") or {}
    if not isinstance(presets_raw, dict):
        raise PageLayoutError(f"{name}.page_layout.presets：要写成 {{名: 参数}}")
    names |= set(map(str, presets_raw))
    presets = {}
    for pn, body in presets_raw.items():
        pn = str(pn)
        body = check_params(body or {}, f"{name}.page_layout.presets.{pn}", allow=("extends",))
        ext = body.get("extends")
        if ext is not None and ext not in names:
            raise PageLayoutError(f"{name}.page_layout.presets.{pn}.extends：没有预设 {ext!r}")
        presets[pn] = body
    default = _check_entry(raw.get("default") or {}, f"{name}.page_layout.default", names)
    if "blocks" in default or "columns" in default:
        raise PageLayoutError(f"{name}.page_layout.default：blocks、columns 只能写在页条目里")
    pages = []
    pr = raw.get("pages") or {}
    if not isinstance(pr, dict):
        raise PageLayoutError(f"{name}.page_layout.pages：要写成 {{页号: 条目}}")
    for expr, entry in pr.items():
        try:
            got = expand(expr)
        except ValueError as e:
            raise PageLayoutError(f"{name}.page_layout.pages：页号 {expr!r} 写错：{e}") from None
        pages.append((str(expr), got, _check_entry(entry, f"{name}.page_layout.pages.{expr}", names)))
    return Layer(name, presets, default, pages)


@dataclass
class Spec:
    """叠好的各层（低层在前）。`resolve_page` 的输入。"""
    layers: list[Layer] = field(default_factory=list)

    def preset_table(self) -> dict[str, dict]:
        out = {k: dict(v) for k, v in PRESETS.items()}
        for ly in self.layers:
            out.update({k: dict(v) for k, v in ly.presets.items()})   # 高层同名预设整条盖低层
        return out

    def pages_named(self) -> list[int]:
        return sorted({p for ly in self.layers for _, got, _ in ly.pages for p in got})


def load_spec(layers: list[tuple[str, Any]]) -> Spec:
    """[(层名, yaml 的 page_layout), …]，低层在前。"""
    out, names = [], set()
    for name, raw in layers:
        ly = load_layer(raw, name, names)
        names |= set(ly.presets)
        out.append(ly)
    return Spec(out)


# ---------------------------------------------------------------- 叠加

@dataclass
class Resolved:
    """一页（或一块、一列）的最终值。`source[键]` ＝ 来源描述（如 "册.pages.54-112 预设 jianzi"）。"""
    values: dict[str, Any]
    source: dict[str, str]
    blocks: list["Resolved"] = field(default_factory=list)
    columns: dict[int, "Resolved"] = field(default_factory=dict)

    def __getitem__(self, k):
        return self.values.get(k)

    def get(self, k, default=None):
        v = self.values.get(k)
        return default if v is None else v

    def explicit(self, k) -> bool:
        """这一项是不是有人写过（不是代码缺省）。"""
        return k in self.source and self.source[k] != "代码缺省"

    @property
    def cut(self) -> str:
        v = self.values.get("cut")
        if v is not None:
            return v
        return "off" if self.values.get("class") in NO_CUT_CLASSES else "on"


def _apply_list_op(old, op):
    base = list(old or [])
    for x in op.get("-") or []:
        while x in base:
            base.remove(x)
    for x in op.get("+") or []:
        if x not in base:
            base.append(x)
    return base


def _put(values, source, k, v, src):
    if v is None:
        values.pop(k, None)
        source[k] = src + "（清空）"
        return
    if k in _MAP_PARAMS and isinstance(v, dict) and isinstance(values.get(k), dict):
        merged = dict(values[k])
        for kk, vv in v.items():
            if vv is None:
                merged.pop(kk, None)
            else:
                merged[kk] = copy.deepcopy(vv)
        values[k] = merged
    elif _is_list_op(v):
        values[k] = _apply_list_op(values.get(k), v)
    else:
        values[k] = copy.deepcopy(v)
    source[k] = src


def _preset_chain(name, table, where) -> list[tuple[str, dict]]:
    """预设 → [(名, 体)…]，最远的祖先在前。循环报错。"""
    chain, seen = [], []
    while name is not None:
        if name in seen:
            raise PageLayoutError(f"{where}：预设循环 {' → '.join(seen + [name])}")
        seen.append(name)
        body = table.get(name)
        if body is None:
            raise PageLayoutError(f"{where}：没有预设 {name!r}")
        chain.append((name, body))
        name = body.get("extends")
    return list(reversed(chain))


def _apply_entry(values, source, entry, src, table):
    pre = entry.get("preset")
    if pre is not None:
        for pn, body in _preset_chain(pre, table, src):
            for k, v in body.items():
                if k != "extends":
                    _put(values, source, k, v, f"{src} 预设 {pn}")
        values["preset"] = pre
        source["preset"] = src
    for k, v in entry.items():
        if k in ("preset", "blocks", "columns"):
            continue
        _put(values, source, k, v, src)


def _entries_for(spec: Spec, page: int):
    """命中本页的条目，按叠加顺序：层低的先，同层区间宽的先，同宽按书写顺序。"""
    hits = []
    for li, ly in enumerate(spec.layers):
        for order, (expr, got, entry) in enumerate(ly.pages):
            if page in got:
                hits.append(((li, -len(got), order), f"{ly.name}.pages.{expr}", entry))
    return [(src, e) for _, src, e in sorted(hits, key=lambda h: h[0])]


def _resolve_columns(parent: Resolved, cols_spec: list[tuple[str, dict]], table) -> dict[int, Resolved]:
    out: dict[int, Resolved] = {}
    hits: dict[int, list] = {}
    for order, (src, spec) in enumerate(cols_spec):
        for expr, entry in spec.items():
            got = expand(expr)
            for c in got:
                hits.setdefault(c, []).append(((order, -len(got)), f"{src}.columns.{expr}", entry))
    for c, hs in sorted(hits.items()):
        v, s = copy.deepcopy(parent.values), dict(parent.source)
        for _, src, entry in sorted(hs, key=lambda h: h[0]):
            _apply_entry(v, s, entry, src, table)
        out[c] = Resolved(v, s)
    return out


def resolve_page(spec: Spec, page: int) -> Resolved:
    """一页的最终值（含块、列）。"""
    table = spec.preset_table()
    values = dict(_CODE_DEFAULT)
    source = {k: "代码缺省" for k in values}
    for ly in spec.layers:
        if ly.default:
            _apply_entry(values, source, ly.default, f"{ly.name}.default", table)
    blocks_spec, blocks_src, cols_spec = None, None, []
    for src, entry in _entries_for(spec, page):
        _apply_entry(values, source, entry, src, table)
        if entry.get("blocks") is not None:          # 块列表整个替换
            blocks_spec, blocks_src = entry["blocks"], src
        if entry.get("columns"):
            cols_spec.append((src, entry["columns"]))
    res = Resolved(values, source)
    if blocks_spec:
        for i, b in enumerate(blocks_spec):
            v, s = copy.deepcopy(values), dict(source)
            bsrc = f"{blocks_src}.blocks[{i}]"
            _apply_entry(v, s, {k: x for k, x in b.items() if k != "kind"}, bsrc, table)
            if b.get("kind") == "skip":
                v["cut"], s["cut"] = "off", bsrc
            blk = Resolved(v, s)
            if b.get("columns"):
                blk.columns = _resolve_columns(blk, [(bsrc, b["columns"])], table)
            res.blocks.append(blk)
    if cols_spec:
        res.columns = _resolve_columns(res, cols_spec, table)
    return res


def effective_table(spec: Spec, pages: list[int]) -> dict[int, dict]:
    """给读口用：{页: {键: [值, 来源]}}（不含块、列）。"""
    out = {}
    for p in pages:
        r = resolve_page(spec, p)
        out[p] = {k: [r.values.get(k), r.source.get(k)] for k in sorted(set(r.values) | set(r.source))}
    return out


# ---------------------------------------------------------------- 自动页型 ⇄ 新分类（第 4 步）

#: 自动页型（`clustering.page_type.PAGE_TYPES`，border_detect_gate 产物的 `page_type`）→ (页类, 预设)。
#: 产物本身不改（改了产物 sha 会牵动下游）；读的人用 `classify` 换成新分类。
AUTO_TYPE_MAP: dict[str, tuple[str, str | None]] = {
    "cover": ("cover", None), "label": ("label", None), "colophon": ("colophon", None),
    "body": ("body", "default"), "blank": ("body", "blank"), "roster": ("body", "roster"),
    "toc": ("body", "toc"), "table": ("body", "table"), "edict": ("body", "edict"),
    "uncertain": ("custom", None),
}


def classify(page_type: str | None, resolved: "Resolved | None" = None) -> dict:
    """一页的新分类：配置里有人写了页类／预设的按配置，没写的按自动页型。
    → {"class", "preset", "class_from": "配置"|"自动"|"缺省", "preset_from": …}。"""
    auto_cls, auto_pre = AUTO_TYPE_MAP.get(page_type or "", (None, None))
    out = {}
    for key, auto in (("class", auto_cls), ("preset", auto_pre)):
        if resolved is not None and resolved.explicit(key):
            out[key], out[f"{key}_from"] = resolved[key], "配置"
        elif auto is not None:
            out[key], out[f"{key}_from"] = auto, "自动"
        else:
            out[key], out[f"{key}_from"] = _CODE_DEFAULT[key], "缺省"
    if out["class"] != "body":
        out["preset"], out["preset_from"] = None, out["class_from"]
    return out
