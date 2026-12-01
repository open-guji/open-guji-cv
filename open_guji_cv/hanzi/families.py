# -*- coding: utf-8 -*-
"""来源家族：数「几家字典认这对字是异体」时，同一路出身的来源只算一家。

为什么要有这一层（2026-11-30 Sheldon 定，设计见 ai-team `通用/设计-字符关系数据接入管线-2026-11-30.md` 第一节）：
关系库按来源标签记边，同一对字一个来源一行。可有些标签其实是同一份材料的两种整理——Unihan 的
kSemanticVariant 与 kZVariant 同出 Unihan；教育部異體字字典经 cjkvi 整理的一份（`twedu`）与以后并进来的字头表
里的异体（同一路，99% 重合）也是一家。按标签数「≥2 家」会把这种重复当成两份独立证据。

家族只收**异体来源**（同 `variants.BRIDGE_SOURCES` 的口径，去掉人定标记 `local:pairkind`）：
简繁与整理表（dypytz、cjkvi-simplified）、部件类推（charcomp）、针对性查询所得（zi:*）不算异体字典，不进家族，
它们的边记在 `PairEvidence.other`。

只读核心包的 `edges.tsv`（在 git 里），不灌 sqlite、不联网；只依赖标准库与 `cv_root`。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from open_guji_cv.cv_root import cv_root

EDGES_TSV = cv_root() / "config" / "hanzi" / "core" / "edges.tsv"

#: 来源标签 → 家族。不在表里的来源不算异体字典。
SOURCE_FAMILY: dict[str, str] = {
    "twedu": "moe",                        # 教育部異體字字典一路
    "hydzd": "hydzd",                      # 漢語大字典
    "yitizi": "yitizi",                    # nk2028/yitizi（单独出现偏弱，见 variants.WEAK_ALONE_SOURCES）
    "unihan:kSemanticVariant": "unihan",
    "unihan:kZVariant": "unihan",
    "local:keben": "keben",                # 本项目刻本实证
}
#: 刻本实证一家就够（同 `groups.edge_pairs.is_auto_pair` 的口径）。
SUFFICIENT_ALONE = frozenset({"keben"})
#: 至少几家才算「字典确证是同一个字」（同 `groups.edge_pairs.MIN_SOURCES`）。
MIN_FAMILIES = 2
#: 算「来源说是异体」的关系类型。
VARIANT_RELS = frozenset({"variant", "z"})
DISTINCT_REL = "distinct"


def family_of(src: str) -> str | None:
    return SOURCE_FAMILY.get(src)


def families(srcs: Iterable[str]) -> tuple[str, ...]:
    """一组来源标签 → 去重排序后的家族。"""
    return tuple(sorted({SOURCE_FAMILY[s] for s in srcs if s in SOURCE_FAMILY}))


def confirmed(fams: Iterable[str]) -> bool:
    """这些家族够不够算「字典确证同字」：≥`MIN_FAMILIES` 家，或有刻本实证。"""
    fs = set(fams)
    return len(fs) >= MIN_FAMILIES or bool(fs & SUFFICIENT_ALONE)


@dataclass(frozen=True)
class PairEvidence:
    """关系库对一对字的说法（不含人定字对表，那张表由调用方另读）。

    ``fams``：认它是异体的字典家族；``other``：别的关系（非家族来源的异体记 ``variant?``，
    另有 simp／related／variant_partial／borrow／spoof）；``distinct``：有人审定「永不并组」的负边。"""
    fams: tuple[str, ...] = ()
    other: tuple[str, ...] = ()
    distinct: bool = False


NO_EVIDENCE = PairEvidence()


def pair_evidence(pairs: Iterable[Iterable[str]], edges_tsv: str | Path | None = None) -> dict[frozenset, PairEvidence]:
    """一批无序字对 → 关系库的说法。只扫一遍 `edges.tsv`；没有边的对不在返回里（当 `NO_EVIDENCE`）。"""
    want = {frozenset(p) for p in pairs}
    want = {k for k in want if len(k) == 2}
    acc: dict[frozenset, dict[str, set[str]]] = {}
    p = Path(edges_tsv) if edges_tsv else EDGES_TSV
    with p.open(encoding="utf-8") as f:
        for line in f:
            col = line.rstrip("\n").split("\t")
            if len(col) < 5:
                continue
            k = frozenset((col[0], col[1]))
            if k in want:
                acc.setdefault(k, {}).setdefault(col[2], set()).add(col[4])
    out: dict[frozenset, PairEvidence] = {}
    for k, rels in acc.items():
        vsrc = set().union(*(rels.get(r, ()) for r in VARIANT_RELS))
        other = {r for r in rels if r not in VARIANT_RELS and r != DISTINCT_REL}
        if vsrc - set(SOURCE_FAMILY):
            other.add("variant?")
        out[k] = PairEvidence(families(vsrc), tuple(sorted(other)), DISTINCT_REL in rels)
    return out
