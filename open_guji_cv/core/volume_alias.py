"""册的旧名表（2026-11-27 用户定册号位数统一；2026-12-13 GUJI-789 起事件、语料表里的旧册名已一次改成新名，不再读时换名）。

**现在还剩的用处只有一个：字形库实例 id（`v2:vol01:…`）是不透明编号、不能改，里面还是旧册名**，
`feedback/lookup`、`clustering/match` 比格号时用 `alias_map`／`rename_key` 把它换成新名再比。事件、语料表一律只认新名。

以下是 11-27 的原始说明，留作来历：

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


**决定表读口的册归属口径（2026-12-22，cv 与 manager `swap/booktext.load_ai_hold` 共用，CV2／GM2 定）**：一行 `text_decision` 属于哪一册，
**以 `cell_key` 首段为准**（按数值认到本册规范名），首段认不出才看 `book` 列；`book` 写成书 ID 之类（康熙 03 的 36 行人裁）不当册名对不上，按格号读。
`cell_key` 首段的位数写错（003／03、001／1）按数值认到唯一一册（同书数值相等的册不止一个则拒认）。cv 的兜底认名（`core/decision_rows._fold_volume_names`）
另有四条不认：非人裁级（AI／machine／未确认读者票）、u 与格号不在同一格（身份账里这个 u 没落过该格号）、被 `extra.migrated_from.id` 指到的已迁旧名行、
`config/volume_fold_hold.jsonl` 点名的格（殿本 9 格异体对）。manager 的 `load_ai_hold` 是「换包时保现字」的保护、不是写字，读者票／AI 级也进 hold，口径可以更宽，
但册归属必须同上。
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


_NAMES_CACHE: dict[str, tuple[int, tuple[str, ...]]] = {}


def volume_names(books_dir: Path | None = None) -> tuple[str, ...]:
    """`books/` 下各册 yaml 的册名（文件名去掉 `.yaml`），排序。读不到目录给空元组。按目录 mtime 缓存。"""
    if books_dir is None:
        from .book import _workspace_books_dir
        books_dir = _workspace_books_dir()
        if books_dir is None:
            return ()
    d = Path(books_dir)
    try:
        sig = d.stat().st_mtime_ns
    except OSError:
        return ()
    hit = _NAMES_CACHE.get(str(d))
    if hit is not None and hit[0] == sig:
        return hit[1]
    import os
    with os.scandir(d) as it:
        names = tuple(sorted(e.name[:-5] for e in it if e.name.endswith(".yaml")))
    _NAMES_CACHE[str(d)] = (sig, names)
    return names


def fold_volume(name: str, names) -> tuple[str, str]:
    """决定表里的册名 → (本册规范名, 状态)。状态：
    `exact`（就是某册名，或 `names` 为空没法比）；`folded`（纯数字、与唯一一册数值相等，如 003→03）；
    `ambiguous`（数值相等的册不止一个，如同时有 2 与 02：拒认，原样返回）；`unknown`（没有对应册，原样返回）。
    只读册名表，不读 aliases（旧名换名是另一回事，见 `alias_map`）。"""
    name = str(name)
    names = [str(n) for n in names]
    if not names or name in names:
        return name, "exact"
    if name.isdigit():
        hit = [n for n in names if n.isdigit() and int(n) == int(name)]
        if len(hit) == 1:
            return hit[0], "folded"
        if len(hit) > 1:
            return name, "ambiguous"
    return name, "unknown"


def canon_volume(name: str, amap: dict[str, str] | None = None) -> str:
    """册名的规范写法，只用来**比较**（不用来写出）：旧名先按 `amap` 换新名，纯数字再去前导零（`01`→`1`）。
    带字母的（`vol01`、`2a`）不按数值合并；`amap` 缺省不换名。"""
    n = str(name)
    if amap and n in amap:
        n = str(amap[n])
    return str(int(n)) if n.isdigit() else n


def same_volume(a: str, b: str, amap: dict[str, str] | None = None) -> bool:
    """两个册名是同一册：写法相同，或按册旧名表（`amap`）换名、纯数字按数值认后相同。

    字形库实例 id 里的册名不改（`v2:01:…`），册现名已经是 `1`：凡拿库键的册名段和本册比的地方都走这里，
    不许 `==`／`!=`／`startswith(book + ":")` 比字面（2026-12-23，脉经 01–06 刻例按字面比对不上现册名 1–6，旧图旧标防护失效）。"""
    return str(a) == str(b) or canon_volume(a, amap) == canon_volume(b, amap)


def key_to_book(key: str, book: str, amap: dict[str, str] | None = None) -> str | None:
    """`册:页:列:格…` 形的键，册名段与 `book` 同册 → 册名段换成 `book` 的键；不是本册（含认不出）→ None。
    `v2:`／`v1:` 前缀原样保留。"""
    k = str(key)
    pre = ""
    for ns in INSTANCE_NS:
        if k.startswith(ns + ":"):
            pre, k = ns + ":", k[len(ns) + 1:]
            break
    head, sep, rest = k.partition(":")
    if not sep or not same_volume(head, book, amap):
        return None
    return f"{pre}{book}:{rest}"


def same_cell_key(a: str, b: str, amap: dict[str, str] | None = None) -> bool:
    """两个字位键（`册:页:列:格`，可带 `v2:`）指同一格：册名段按 `same_volume`，其余逐字相同。"""
    def split(k: str):
        k = str(k)
        for ns in INSTANCE_NS:
            if k.startswith(ns + ":"):
                k = k[len(ns) + 1:]
                break
        head, _, rest = k.partition(":")
        return head, rest
    ha, ra = split(a)
    hb, rb = split(b)
    return ra == rb and same_volume(ha, hb, amap)

