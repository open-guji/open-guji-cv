"""册的旧名（2026-11-27 用户定册号位数统一、老书 cv 册名也改）：读的时候把旧名换成新名。

## 为什么

册名改了（殿本 `vol01`→`01`、脉经 `01`→`1`、北行 `bxgb`→`1`…），中心库里挂着旧名的记录有几十万行
（事件、锚点、钉子账、清单）。逐行改写风险大，也破「只追加」的规矩。所以**旧记录不改写**：
册 yaml 写 `aliases: [vol01]`，事件等读取入口在内存里把旧名换成新名，下游读者看到的全是新名。
从改名那天起新写的记录一律用新名。

## 规定

- 册 yaml（`books/<新名>.yaml`）写 `aliases:`，列这册以前用过的册名；一个旧名只许属于一册。
- 换的地方：`target.book`、`target.key` 里册名那一段、`payload` 的 `cell`／`book`，
  以及顶层 `book`（uid 流）。事件 id、批次名、`migrated_from` 之类的历史记录不换。
- **字形库实例 id 不换**（`v2:vol01:…`、`payload.instance_id`）：字形库不改名，实例 id 是不透明编号，
  换了就对不上库里的实例（如 glyph_audit 撤库事件）。
- 没有任何册写 `aliases` 时什么都不做（老书行为逐位不变）。
- **纯数字册名按数值认**（用户 11-27 定册号按数值认；2026-12-06 总管定收进这里作唯一实现）：
  `2`／`02`／`002` 是同一册；带字母的（`vol02`、`2a`）不按数值合并，`102` 与 `02` 也不是同一册。
  对外入口 `same_number`、`match_number`、`resolve_volume`；manager 的交单核册名（`resolve_name`）、
  events route 的册目录兜底（#1865）、旧人裁键都调这里，不各写一份。

只读 yaml，不进任何 Step 的指纹。
"""
from __future__ import annotations

import re
from pathlib import Path

#: 带前缀的键（`cols:vol02:171`、`colborder:vol01:47:2:top`）：前缀以字母开头。字形库实例命名空间（`v2:`、`v1:`）除外。
#: 字形库实例 id 的命名空间前缀：实例 id 不透明，改册名不换（11-27）。
INSTANCE_NS = frozenset({"v1", "v2"})
_PREFIXED = re.compile(r"^(?P<pre>[a-z][a-z0-9_]*):(?P<book>[^:/]+)(?P<rest>[:/].*)?$")
_PLAIN = re.compile(r"^(?P<book>[^:/]+)(?P<rest>[:/].*)$")

_FILE_CACHE: dict[str, tuple[tuple[int, int], tuple[str, ...]]] = {}


def _aliases_of(p: Path) -> tuple[str, ...]:
    st = p.stat()
    sig = (st.st_mtime_ns, st.st_size)
    hit = _FILE_CACHE.get(str(p))
    if hit is not None and hit[0] == sig:
        return hit[1]
    out: tuple[str, ...] = ()
    text = p.read_text(encoding="utf-8")
    if "aliases" in text:
        import yaml
        try:
            d = yaml.safe_load(text)
        except yaml.YAMLError:
            d = None
        v = d.get("aliases") if isinstance(d, dict) else None
        if isinstance(v, (list, tuple)):
            out = tuple(str(x) for x in v if x not in (None, ""))
        elif v not in (None, ""):
            out = (str(v),)
    _FILE_CACHE[str(p)] = (sig, out)
    return out


def alias_map(books_dir: Path | None) -> dict[str, str]:
    """`books/` 下各册 yaml 的 `aliases` → {旧名: 新名}。读不到目录给空表。

    每次只 stat 各 yaml，内容按 (mtime, 大小) 缓存。同一个旧名写在两册里报错（不猜）。"""
    if books_dir is None:
        from .book import _workspace_books_dir
        books_dir = _workspace_books_dir()
        if books_dir is None:
            return {}
    d = Path(books_dir)
    if not d.is_dir():
        return {}
    out: dict[str, str] = {}
    # os.scandir＋按名排序（2026-12-08）：原先 sorted(d.glob(...)) 逐个比 Path，全唐文 250 册每次约 4 ms，热路径上一页调上千次。
    # 同一目录里 Path 的次序就是文件名的次序（Windows 不分大小写），结果不变。
    import os
    with os.scandir(d) as it:
        names_in = [e.name for e in it if e.name.endswith(".yaml")]
    names_in.sort(key=(str.lower if os.name == "nt" else None))
    for fn in names_in:
        p = d / fn
        try:
            names = _aliases_of(p)
        except OSError:
            continue
        for a in names:
            if a in out and out[a] != p.stem:
                raise ValueError(f"册旧名 {a} 同时写在 {out[a]}.yaml 与 {p.stem}.yaml 的 aliases 里")
            if a != p.stem:
                out[a] = p.stem
    return out


def names_for(book: str, books_dir: Path | None = None) -> frozenset[str]:
    """本册名＋本册 yaml `aliases` 里的旧名。读按册过滤的表（格位表、钉位表、改格表）时用，表不改写。"""
    return frozenset({book, *(a for a, n in alias_map(books_dir).items() if n == book)})


def rename_key(key: str | None, amap: dict[str, str]) -> str | None:
    """键里册名那一段换成新名：`vol01:22:5:4`、`vol01/50:7:21`、`cols:vol02:171`；`v2:vol01:…` 是字形库实例 id，不换。"""
    if not key or not amap:
        return key
    if key in amap:
        return amap[key]
    m = _PLAIN.match(key)
    if m and m.group("book") in amap:
        return amap[m.group("book")] + m.group("rest")
    m = _PREFIXED.match(key)
    if m and m.group("pre") not in INSTANCE_NS and m.group("book") in amap:
        return f"{m.group('pre')}:{amap[m.group('book')]}{m.group('rest') or ''}"
    return key


_PAYLOAD_KEYS = ("cell",)


def alias_event_dict(e: dict, amap: dict[str, str]) -> dict:
    """事件 dict 换名；没有要换的原样返回同一个对象，有就返回改过的浅拷贝（不改入参）。"""
    if not amap:
        return e
    out = e
    t = e.get("target")
    if isinstance(t, dict):
        nb, nk = t.get("book"), rename_key(t.get("key"), amap)
        if nb in amap:
            nb = amap[nb]
        if nb != t.get("book") or nk != t.get("key"):
            out = dict(out)
            out["target"] = {**t, "book": nb, "key": nk} if "book" in t else {**t, "key": nk}
    p = e.get("payload")
    if isinstance(p, dict):
        upd = {k: rename_key(p[k], amap) for k in _PAYLOAD_KEYS if isinstance(p.get(k), str)}
        if isinstance(p.get("book"), str) and p["book"] in amap:
            upd["book"] = amap[p["book"]]
        upd = {k: v for k, v in upd.items() if v != p.get(k)}
        if upd:
            out = dict(out) if out is e else out
            out["payload"] = {**p, **upd}
    if isinstance(e.get("book"), str) and e["book"] in amap:
        out = dict(out) if out is e else out
        out["book"] = amap[e["book"]]
    return out


def same_number(a: str, b: str) -> bool:
    """两个册名都是纯数字、且数值相等（`02`≡`2`≡`002`）。带字母、空串的一律 False；完全相同的名字不算在这里。"""
    a, b = str(a), str(b)
    return a.isdigit() and b.isdigit() and a != b and int(a) == int(b)


def match_number(name: str, candidates) -> str | None:
    """`candidates` 里与 `name` 按数值相等的那一个（含同名）；没有或不止一个（如同时有 `2` 与 `02`）给 None，不猜。"""
    name = str(name)
    if not name.isdigit():
        return None
    hit = [str(c) for c in candidates if str(c).isdigit() and int(c) == int(name)]
    return hit[0] if len(hit) == 1 else None


def resolve_volume(name: str, books) -> tuple[str | None, str]:
    """册名 → 现名。`books` 是 `[(现名, 旧名们)]` 或 `{现名: 旧名们}`。

    依次：就是现名 → `("现名", "exact")`；是某册 `aliases` 里的旧名 → `(新名, "alias")`；
    纯数字且与唯一一个纯数字现名数值相等 → `(现名, "number")`；都不是 → `(None, "")`。"""
    pairs = list(books.items()) if isinstance(books, dict) else list(books)
    names = [str(n) for n, _ in pairs]
    name = str(name)
    if name in names:
        return name, "exact"
    for n, al in pairs:
        if name in [str(a) for a in (al or [])]:
            return str(n), "alias"
    hit = match_number(name, names)
    if hit is not None:
        return hit, "number"
    return None, ""
