"""规范 IDS（v1，CV3 2026-12-04）：每字一棵树，叶子固定是基础部件，中间层是成字的合成部件。

数据就是权威：`config/std_ids/ids_v1.tsv`（每字一层拆法）与 `config/std_ids/components_v1.tsv`
（基础部件，带本项目编号 `P0001`…）。口径与列见 `doc/formats/std_ids.md`。

- `first_level(ch)`：一层拆法（树），子节点是基础部件或别的合成字；
- `expand(ch)`：递归展开到基础部件；`leaves(ch)`：叶子列表；
- `key(ch)`：比对键（同向嵌套摊平、附形归主形），给 IDS 模糊查字、跨表对照用。

无码部件在 IDS 里写 `{P0123}`。本模块只依赖标准库（hanzi 包在 L0）。
"""
from __future__ import annotations

from functools import lru_cache

from open_guji_cv.cv_root import cv_root

ARITY: dict[str, int] = {
    "⿰": 2, "⿱": 2, "⿲": 3, "⿳": 3, "⿴": 2, "⿵": 2, "⿶": 2, "⿷": 2,
    "⿸": 2, "⿹": 2, "⿺": 2, "⿻": 2, "⿼": 2, "⿽": 2, "⿾": 1, "⿿": 1, "㇯": 2,
}

#: 附形 → 主形（只用于比对键与部首类，不改规范树；附形本身是独立的基础部件）
MAIN_FORM: dict[str, str] = dict(zip(
    "訁釒飠𩙿糹𧾷礻衤忄㣺氵氺扌亻犭刂𥫗艹罒灬爫攵辶𤣩歺⺼耂覀牜𦍌⺶⺌",
    "言金食食糸足示衣心心水水手人犬刀竹艸网火爪攴辵玉歹肉老襾牛羊羊小"))

TABLE = "ids_v1.tsv"
COMPONENTS = "components_v1.tsv"


def is_stroke(c: str) -> bool:
    return len(c) == 1 and 0x31C0 <= ord(c) <= 0x31EF


def _ids_dir():
    return cv_root() / "config" / "std_ids"


def _rows(name: str):
    with open(_ids_dir() / name, encoding="utf-8") as f:
        for ln in f:
            if ln.startswith("#") or not ln.strip():
                continue
            yield ln.rstrip("\n").split("\t")


@lru_cache(maxsize=1)
def components() -> dict[str, dict]:
    """键：部件写法（成字部件是字本身，无码部件是 `{P0123}`）→ 行。"""
    cols = ("pid", "char", "cp", "tier", "n_uro_a", "strokes", "main", "kangxi", "stds", "name", "note")
    out = {}
    for f in _rows(COMPONENTS):
        r = dict(zip(cols, f + [""] * (len(cols) - len(f))))
        out[r["char"] or "{" + r["pid"] + "}"] = r
    return out


@lru_cache(maxsize=1)
def table() -> dict[str, tuple[str, str]]:
    """字 → (一层 IDS, kind)。kind：base / comp / atom。"""
    return {f[0]: (f[1], f[2]) for f in _rows(TABLE)}


def tokenize(seq: str) -> list[str]:
    out, i = [], 0
    while i < len(seq):
        if seq[i] == "{":
            j = seq.index("}", i)
            out.append(seq[i:j + 1]); i = j + 1
        else:
            out.append(seq[i]); i += 1
    return out


def parse(seq: str):
    """前缀 IDS → 树：叶子是 str，内部节点是 (结构符, 子…)。"""
    toks, pos = tokenize(seq), 0

    def rec():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t in ARITY:
            return (t, *[rec() for _ in range(ARITY[t])])
        return t
    tree = rec()
    if pos != len(toks):
        raise ValueError(f"IDS 有多余部分：{seq}")
    return tree


def to_str(t) -> str:
    return t if isinstance(t, str) else t[0] + "".join(to_str(k) for k in t[1:])


def is_basic(x: str) -> bool:
    return x in components()


def first_level(ch: str):
    """一层拆法；基础部件、不拆的整字、表里没有的字返回字本身。"""
    row = table().get(ch)
    if row is None or row[1] != "comp":
        return ch
    return parse(row[0])


def expand(ch: str, _stack: tuple = ()):
    """递归展开到基础部件（合成字逐层换成它的一层拆法）。"""
    if is_basic(ch) or ch in _stack:
        return ch
    t = first_level(ch)
    if isinstance(t, str):
        return t

    def rec(x):
        if isinstance(x, str):
            return expand(x, _stack + (ch,))
        return (x[0], *[rec(k) for k in x[1:]])
    return rec(t)


def leaves(ch: str) -> list[str]:
    def rec(t):
        return [t] if isinstance(t, str) else [y for k in t[1:] for y in rec(k)]
    return rec(expand(ch))


def flat(t):
    """同向嵌套摊平：⿰a⿰bc 与 ⿲abc 同键；⿱ 同理。"""
    if isinstance(t, str):
        return t
    kids = [flat(k) for k in t[1:]]
    for ops, tag in (("⿰⿲", "H"), ("⿱⿳", "V")):
        if t[0] in ops:
            out = []
            for k in kids:
                out.extend(k[1:] if (not isinstance(k, str) and k[0] == tag) else [k])
            return (tag, *out)
    return (t[0], *kids)


def key(x) -> str:
    """比对键：字、IDS 串或树都行。叶子逐个展开到基础部件 → 同向摊平 → 附形归主形。
    同一个字不论各家拆到多深，键都相同；用来做 IDS 模糊查字、跨表对照。"""
    if isinstance(x, str):
        x = x if len(tokenize(x)) == 1 else parse(x)

    def exp(t):
        if isinstance(t, str):
            return expand(t)
        return (t[0], *[exp(k) for k in t[1:]])

    def rec(t):
        if isinstance(t, str):
            return MAIN_FORM.get(t, t)
        return (t[0], *[rec(k) for k in t[1:]])

    def ser(t):
        return t if isinstance(t, str) else t[0] + "(" + ",".join(ser(k) for k in t[1:]) + ")"
    return ser(rec(flat(exp(x))))
