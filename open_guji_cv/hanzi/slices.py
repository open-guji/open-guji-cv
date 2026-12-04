# -*- coding: utf-8 -*-
"""库的「切片指纹」：某一步**真正读的那一小片**库内容的摘要，进那一步的参数指纹（GUJI-hanzi V1）。

## 为什么不用整库版本号

库一更新（加一个来源、改一条小表），整库版本号就变；可读异体族的那几步只用到 `variant/variant_partial/z/related`
和 `distinct` 这几类边，这一片没变，它们的产物就不该过期。所以指纹认**内容**：读哪片、就摘哪片的去重有序集合，
跟库版本号、边的来源标签、备注、行序都无关。

## 缺省基线

下面的 `BASELINE_*` 是接入时（库 `hanzi-6793f7864c8f`）各片的摘要。参数里 `hanzi` 字段与基线相同时**不进指纹**
（序列化时丢掉），已有产物逐位不变；库这一片变了才多出键、读它的步过期。基线是常量、写进代码，不随库走。

## 约束

- 本模块和 `hanzi` 包其余部分一样不进 Step 的 `code_deps`（加一项会让组合代码指纹变）。摘要算法**不许改**；
  真要改，同时换掉各 `BASELINE_*`，读它的那几步会因基线变了而过期（`tests/decide/test_hanzi_slices.py` 守着基线＝接入版现算值）。
- 只用标准库；读的文件是清单点名、核过 sha 的 `core/edges.tsv`（`hanzi.pack.Pack`）。
"""
from __future__ import annotations

import hashlib
from functools import lru_cache

from . import schema as S

#: 异体族那片：`HanziDB.family` 缺省走的关系（`FAMILY_RELS`）加人审定的负边 `distinct`（它会把成员剔掉）。
FAMILY_SLICE_RELS = frozenset(S.FAMILY_RELS) | {S.DISTINCT}

#: 接入时库 `hanzi-6793f7864c8f` 的各片摘要（见 `tests/decide/test_hanzi_slices.py`：基线必须等于该版现算的值）。
BASELINE_VERSION = "hanzi-6793f7864c8f"
BASELINE_FAMILY = "fam-35386c2ef497"
BASELINE_VARIANT = "var-da1103c2acd6"
BASELINE_SIMP = "simp-7983c32e3c47"

#: 简繁对那片的来源：至少两个都给了才算（与 `steps.seed_admit_lanes.simp_pairs` 同口径，测试核对两处一致）。
SIMP_SRC = frozenset({"cjkvi-simplified", "hydzd", "unihan:kSimplifiedVariant", "unihan:kTraditionalVariant"})

EDGES_KEY = "core/edges.tsv"


def _edges_file(version: str | None):
    from .pack import Pack
    pk = Pack(version or None)
    return pk.version, pk._file(EDGES_KEY, pk.manifest["files"][EDGES_KEY])


def _digest(tag: str, rows) -> str:
    h = hashlib.sha256()
    for r in sorted(rows):
        h.update("\t".join(r).encode("utf-8"))
        h.update(b"\n")
    return f"{tag}-{h.hexdigest()[:12]}"


def _lines(path):
    with open(path, encoding="utf-8", newline="") as f:
        for ln in f:
            t = ln.rstrip("\r\n").split("\t")
            if len(t) > 2:
                yield t


@lru_cache(maxsize=8)
def _family_rows(version: str | None) -> frozenset:
    _, p = _edges_file(version)
    out = set()
    for t in _lines(p):
        if t[2] in FAMILY_SLICE_RELS:
            a, b = (t[0], t[1]) if t[0] <= t[1] else (t[1], t[0])
            out.add((a, b, t[2]))
    return frozenset(out)


@lru_cache(maxsize=8)
def _variant_rows(version: str | None) -> frozenset:
    _, p = _edges_file(version)
    out = set()
    for t in _lines(p):
        if t[2] == S.VARIANT and len(t[0]) == 1 and len(t[1]) == 1:
            a, b = (t[0], t[1]) if t[0] <= t[1] else (t[1], t[0])
            out.add((a, b))
    return frozenset(out)


@lru_cache(maxsize=8)
def _simp_rows(version: str | None) -> frozenset:
    _, p = _edges_file(version)
    src: dict = {}
    for t in _lines(p):
        if len(t) > 4 and t[2] == S.SIMP and t[4] in SIMP_SRC and t[0] != t[1]:
            src.setdefault((t[0], t[1]), set()).add(t[4])
    return frozenset(k for k, v in src.items() if len(v) >= 2)


def family_digest(version: str | None = None) -> str:
    """异体族那片的摘要：去重后的 (小码位字, 大码位字, 关系) 有序集合。`HanziDB.family()` 只读这片。"""
    return _digest("fam", _family_rows(version))


def variant_digest(version: str | None = None) -> str:
    """单字对的 `variant` 边（无向）摘要：`gates.decide_gate._edge_variants`、`clustering.fuse_score._edge_variants` 读这片。"""
    return _digest("var", _variant_rows(version))


def simp_digest(version: str | None = None) -> str:
    """简繁对那片的摘要：有向 (繁, 简) 集合，只含至少两个简繁来源都给了的行。`seed_admit_lanes.simp_pairs()` 读这片。"""
    return _digest("simp", _simp_rows(version))


def drop_baseline(value: str, baseline: str) -> str:
    """与基线相同就返回空（＝不进指纹）。"""
    return "" if value == baseline else value
