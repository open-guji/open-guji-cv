"""改册 yaml 里的 page_layout（给 manager 的探测、登记命令用，2027-01-02）。

都在 ruamel 往返读出的映射上改（注释、排版尽量不动），只动 `page_layout.pages`：
- `add_kind(data, kind, pages)`：按页型（page_kinds 的叫法：cover、table、roster、juanti、guanxian、juanshou、no_ref、
  layout_off、column_grid、body）给这些页加上；页上还没有预设就用预设（table、roster…），有了就写成开关（roster: on）。
  已有的不动、不覆盖；返回真加上的页。
- `remove_kind(data, kind, pages)`：这些页拿掉这个页型（区间条目按需拆开）。返回真拿掉的页。
- `add_page_params(data, page, params)`：给单页条目加参数（cols、columns…），已写的不覆盖；返回加了几项。
"""
from __future__ import annotations

from .page_layout import CLASSES, PRESETS, expand
from .page_layout_compat import _PRESET_BODY, _ranges

#: 页型 → 页上要有的 (参数, 值)
KIND_KEYS: dict[str, dict] = {
    "cover": {"class": "cover"}, "body": {"class": "body"},
    "table": {"table": "on", "cut": "off"},          # 旧写法的表格页＝整页跳过；要按表格切改写 cut: on
    "roster": {"roster": "on"}, "juanti": {"juanti": "on"}, "guanxian": {"guanxian": "on"},
    "juanshou": {"period_pull": "off"}, "no_ref": {"ref": "none"},
    "layout_off": {"layout_table": "off"}, "column_grid": {"column_grid": "on"},
}
_PRESET_FOR = {"table": "table", "roster": "roster", "juanti": "juanti", "guanxian": "guanxian", "juanshou": "juanshou"}


def _pages(data):
    pl = data.get("page_layout")
    if pl is None:
        data["page_layout"] = pl = {}
    pg = pl.get("pages")
    if pg is None:
        pl["pages"] = pg = {}
    return pg


def _as_dict(v):
    if isinstance(v, str):
        return {"class": v} if v in CLASSES or v not in PRESETS else {"preset": v}
    return v if v is not None else {}


def _short(e: dict):
    return next(iter(e.values())) if list(e) in (["class"], ["preset"]) else e


def _merge_entry(pg, key, e: dict) -> None:
    """条目 `e` 并进 pages[key]（已有的键不覆盖；两边预设不同时，`e` 的预设展开成开关）。"""
    if key not in pg:
        pg[key] = _short(dict(e))
        return
    cur = dict(_as_dict(pg[key]))
    add = dict(e)
    pre = add.pop("preset", None)
    if pre and cur.get("preset") not in (None, pre):
        for k, v in PRESETS.get(pre, {}).items():
            add.setdefault(k, v)
    elif pre:
        cur.setdefault("preset", pre)
    for k, v in add.items():
        cur.setdefault(k, v)
    pg[key] = _short(cur)


def _resolved_has(pages, p, key, val) -> bool:
    for k, v in pages.items():
        if p in expand(str(k)):
            e = _as_dict(v)
            if e.get(key) == val:
                return True
            pre = e.get("preset")
            if pre and PRESETS.get(pre, {}).get(key) == val:
                return True
    return False


def add_kind(data, kind: str, pages) -> list[int]:
    want = KIND_KEYS[kind]
    pg = _pages(data)
    fresh = [p for p in sorted(set(int(x) for x in pages))
             if not all(_resolved_has(pg, p, k, v) for k, v in want.items())]
    for r in _ranges(fresh):
        pre = _PRESET_FOR.get(kind)
        add = dict(want)
        if pre:
            for k in _PRESET_BODY[pre]:
                add.pop(k, None)
            add = {"preset": pre, **add}
        _merge_entry(pg, r, add)
    return fresh


def remove_kind(data, kind: str, pages) -> list[int]:
    want = KIND_KEYS[kind]
    pg = _pages(data)
    drop = set(int(x) for x in pages)
    gone = set()
    for k in list(pg):
        e = _as_dict(pg[k])
        hit = [kk for kk, vv in want.items() if e.get(kk) == vv] + \
              (["preset"] if e.get("preset") == _PRESET_FOR.get(kind) else [])
        if not hit:
            continue
        span = expand(str(k))
        inter = [p for p in span if p in drop]
        if not inter:
            continue
        gone |= set(inter)
        rest = {kk: vv for kk, vv in e.items() if kk not in hit}
        keep = [p for p in span if p not in drop]
        del pg[k]
        for r in _ranges(keep):                       # 没拿掉的页：原条目照旧
            _merge_entry(pg, r, e)
        if rest:                                      # 拿掉的页：留下别的参数
            for r in _ranges(inter):
                _merge_entry(pg, r, rest)
    return sorted(gone)


def add_page_params(data, page: int, params: dict) -> int:
    pg = _pages(data)
    key = str(int(page))
    e = dict(_as_dict(pg.get(key))) if key in pg else {}
    n = 0
    for k, v in params.items():
        if k == "columns" and isinstance(v, dict):
            cols = dict(e.get("columns") or {})
            for c, cv in v.items():
                if str(c) not in {str(x) for x in cols}:
                    cols[str(c)] = cv
                    n += 1
            e["columns"] = cols
        elif k not in e:
            e[k] = v
            n += 1
    if n:
        pg[key] = e
    return n
