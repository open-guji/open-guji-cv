"""异体字关系层查询：懒加载 ``config/variants/variants.json``。

与 ``open_guji_cv.clustering.variants.VariantMap``（异体→本版正字的语义层
归并，供 LM）不同，这里是**关系层**：带来源标签，不做归并。
用途：候选融合时判断两个候选是否互为异体、字形库检索的同义展开、
本书用字账（``variant_ledger``）的分组与分级。

表由 ``scripts/build_variants.py`` 构建，两个部分：

- ``pairs[a][b] = [来源标签]``：**无向**，只存 ``ord(a) < ord(b)`` 一侧，本模块
  负责双向展开。管「有没有关系」。
- ``directed[异体][正字] = [来源标签]``（2026-09-05 起）：只收带方向的来源
  （twedu / hydzd / dypytz / cjkvi-simplified / unihan 简繁）。管「哪边是正字」——
  一对多的判定、跨书统一键 ``canonical`` 都靠它。旧表没有这一节时照常工作，
  只是方向类查询全空。

来源标签：``unihan:kSemanticVariant`` 等六个 Unihan 属性、``twedu``、``hydzd``、
``hydzd-borrowed``、``dypytz``、``cjkvi-simplified``、``yitizi``。

## 来源分级只是先验

``unihan:kSpoofingVariant`` 是**形近易混字，不是异体字**；``hydzd-borrowed`` 是
通假。这两个永不当异体用。但反过来，「高置信来源」也不等于「刻本异体」：
twedu 既收 㕔~廳，也收古文 上~二、人~几；kSemanticVariant 既给 䙝~褻 也给
子~只。所以本模块的 ``edge_tier()`` 只给 T1/T2/T3 的**先验**，一对字最终归哪一类
由本书用字账（整理本用形 + 人裁）定——见 ``variant_strategy.md`` §1.1、§3。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
from dataclasses import dataclass
from pathlib import Path

DEFAULT_VARIANTS_JSON = (cv_root()
                         / "config" / "variants" / "variants.json")

#: ``variant_group()`` 默认采信的高置信来源——用于**候选池展开**（字形库同义
#: 检索、生僻字大表），宁多勿少。**不是**准入桥的白名单（见 BRIDGE_SOURCES）。
#: unihan（除 kSpoofingVariant）+ twedu + yitizi；hydzd / dypytz /
#: cjkvi-simplified 噪声与桥接边偏多，要用需显式传入。
HIGH_CONFIDENCE_SOURCES = frozenset({
    "unihan:kSemanticVariant", "unihan:kSpecializedSemanticVariant",
    "unihan:kZVariant", "unihan:kSimplifiedVariant",
    "unihan:kTraditionalVariant",
    "twedu", "yitizi", "local:pairkind",
})

# ── 来源分级（variant_strategy.md §3.1）─────────────────────
#: 异体来源：这条边可以是「同词异形」。准入桥的候选（最终还要过用字账）。
BRIDGE_SOURCES = frozenset({
    "twedu", "hydzd", "unihan:kSemanticVariant", "unihan:kZVariant", "yitizi",
    # local:keben —— config/variants/local_edges.json 的手工补边。公开库一家都没收、
    # 但**本书刻本实证过**的同字异形（首例 㫖—旨，各家资料里 㫖 是孤立点）。
    # 刻例是我们能拿到的最硬的证据，所以进桥；准入照样还要过本书用字账。
    "local:keben",
    # local:pairkind —— 字对关系表（pair_kind.py）里判 V 的对，人定或强源判定
    "local:pairkind",
})
#: 单独出现不够格：yitizi 把 ytenx + OpenCC 混在一起且不可溯源，
#: 只有它一家的边（來~勅、某~私、藝~芸）最可疑。
WEAK_ALONE_SOURCES = frozenset({"yitizi"})
#: T2 标记：Unihan 官方的「只在某些义项同」。
T2_SOURCES = frozenset({"unihan:kSpecializedSemanticVariant"})
#: 简繁 / 1955 年整理表：只作关系证据，对繁体刻本方向是反的，单独出现不当异体。
SIMPLIFIED_SOURCES = frozenset({
    "cjkvi-simplified", "unihan:kSimplifiedVariant",
    "unihan:kTraditionalVariant", "dypytz",
})
#: 永不当异体：形近易混（防钓鱼域名用的）、通假（不同的词）。
NEVER_SOURCES = frozenset({"unihan:kSpoofingVariant", "hydzd-borrowed"})


@dataclass(frozen=True)
class VariantEdge:
    """一对字在关系层的「是不是异体」事实，**放行与归因共用这一个口径**（A24 V01 深挖 11-06，第 7 轮）。

    ``tier``：T1 纯异体／T2 互通·一对多／T3 通假·形近·简繁；``None`` 无边。
    ``sources``：边的来源标签；``n_bridge``：其中异体来源（``BRIDGE_SOURCES``）个数；
    ``never_only``：只有 ``NEVER_SOURCES``（形近易混、通假）来源。
    """
    tier: str | None
    sources: tuple[str, ...] = ()
    n_bridge: int = 0
    never_only: bool = False

    @property
    def has_edge(self) -> bool:
        """有边（任一来源收录，含通假形近）——等价 ``are_variants``，护栏类判法（宁多拦）用它。"""
        return self.tier is not None

    @property
    def is_variant(self) -> bool:
        """算同词异体：T1 或 T2；T3（通假、形近、简繁）不算。**归因（V01）与放行都认这条**。"""
        return self.tier in ("T1", "T2")

    @property
    def is_pure(self) -> bool:
        """纯异体且来源够（T1 且 ≥2 个异体来源）——只有 ``edge_pair`` 暂归一要这条更严的口径（放行比归因严，有意的）。"""
        return self.tier == "T1" and self.n_bridge >= 2


def _apply_pair_kinds(pairs: dict, directed: dict | None):
    """字对关系表套到关系图上：C（纯形近）的边两个方向都删（含有向的正字←异体）；V（同义异体）补一条 `local:pairkind` 边。"""
    from .pair_kind import TAG, V, load_pair_kinds
    kinds = load_pair_kinds()
    if not kinds:
        return pairs, directed
    pairs = {a: {b: list(t) for b, t in bs.items()} for a, bs in pairs.items()}
    directed = {a: {b: list(t) for b, t in bs.items()} for a, bs in (directed or {}).items()}
    for key, k in kinds.items():
        a, b = sorted(key)
        if k == V:
            # 两个方向的来源并起来再补 TAG：原文件常只存一个方向（pairs[冡][冢]），只往空的反方向写 [TAG]
            # 会在建图时（adj 两向互写）把原来源盖掉，V 对 n_bridge 掉到 1、edge_pair 不再认（QTW 11-22 #1781 对比后查出）。
            tags = sorted(set(pairs.get(a, {}).get(b, [])) | set(pairs.get(b, {}).get(a, [])) | {TAG})
            for x, y in ((a, b), (b, a)):
                pairs.setdefault(x, {})[y] = list(tags)
        else:
            for x, y in ((a, b), (b, a)):
                pairs.get(x, {}).pop(y, None)
                directed.get(x, {}).pop(y, None)
    return pairs, directed


_PAIRKIND_TAG = "local:pairkind"      # 同 pair_kind.TAG（这里不 import，免得模块加载时成环）


class VariantGraph:
    """异体关系图：无向邻接（``pairs``）+ 有向 正字←异体（``directed``）。"""

    def __init__(self, pairs: dict[str, dict[str, list[str]]],
                 directed: dict[str, dict[str, list[str]]] | None = None):
        adj: dict[str, dict[str, tuple[str, ...]]] = {}
        for a, bs in pairs.items():
            for b, tags in bs.items():
                t = tuple(sorted(tags))
                adj.setdefault(a, {})[b] = t
                adj.setdefault(b, {})[a] = t
        self._adj = adj
        # 异体 → {正字: 标签}，以及反向 正字 → {异体: 标签}
        reg: dict[str, dict[str, tuple[str, ...]]] = {}
        var: dict[str, dict[str, tuple[str, ...]]] = {}
        for v, rs in (directed or {}).items():
            for r, tags in rs.items():
                t = tuple(sorted(tags))
                reg.setdefault(v, {})[r] = t
                var.setdefault(r, {})[v] = t
        self._reg = reg
        self._var = var

    @classmethod
    def load(cls, path: str | Path | None = None) -> "VariantGraph":
        import json
        p = Path(path) if path else DEFAULT_VARIANTS_JSON
        if not p.exists():
            raise FileNotFoundError(
                f"找不到 {p}——先跑 python scripts/build_variants.py 构建")
        with open(p, "r", encoding="utf-8") as f:
            doc = json.load(f)
        pairs, directed = doc["pairs"], doc.get("directed")
        if not path:                                   # 默认关系图套字对关系表（pair_kind.py）：C 删边、V 补边
            pairs, directed = _apply_pair_kinds(pairs, directed)
        return cls(pairs, directed)

    # ── 无向：有没有关系 ──────────────────────────────────

    def variants_of(self, char: str) -> list[tuple[str, tuple[str, ...]]]:
        """char 的直接异体（一跳邻居）→ ``[(异体字, (来源标签…)), …]``。

        含 kSpoofingVariant 边——按标签自行过滤。结果按码位排序。
        """
        bs = self._adj.get(char, {})
        return [(b, bs[b]) for b in sorted(bs)]

    def sources_of(self, a: str, b: str) -> tuple[str, ...]:
        """a、b 之间这条边的来源标签（无边返回空元组）。方向无关。"""
        return self._adj.get(a, {}).get(b, ())

    def are_variants(self, a: str, b: str) -> bool:
        """a、b 是否有直接异体关系（任一来源收录即算）。方向无关。"""
        return b in self._adj.get(a, {})

    def variant_group(self, char: str,
                      sources: frozenset[str] | set[str] | None
                      = HIGH_CONFIDENCE_SOURCES) -> set[str]:
        """char 所在异体组（连通分量展开，含 char 自身）。

        **风险须知**：异体关系不传递——「甲~乙」「乙~丙」推不出
        「甲~丙」，多义字会把不相干的组桥接成大团（低置信来源全开时
        最大连通分量可达数百字）。所以默认只沿高置信来源
        （``HIGH_CONFIDENCE_SOURCES``：unihan 非 spoofing + twedu +
        yitizi）的边扩展；``sources=None`` 表示全部来源都走，团会
        显著变大，风险自负。即便默认档，展开结果也只该当**候选池**
        用（如字形库同义检索），不能当「这些字等价」的结论。

        :param sources: 采信的来源标签集合；边的标签与之有交集才走。
        """
        group = {char}
        stack = [char]
        while stack:
            cur = stack.pop()
            for nxt, tags in self._adj.get(cur, {}).items():
                if nxt in group:
                    continue
                if sources is not None and not (set(tags) & set(sources)):
                    continue
                group.add(nxt)
                stack.append(nxt)
        return group

    # ── 有向：哪边是正字 ──────────────────────────────────

    def regulars_of(self, char: str,
                    sources: frozenset[str] | set[str] | None = None
                    ) -> list[tuple[str, tuple[str, ...]]]:
        """char 作为异体时，各来源指认的正字 → ``[(正字, (标签…)), …]``。

        ``sources`` 非空时只留标签有交集的。不在 ``directed`` 里 → 空。
        """
        rs = self._reg.get(char, {})
        out = [(r, rs[r]) for r in sorted(rs)
               if sources is None or set(rs[r]) & set(sources)]
        return out

    def irregulars_of(self, char: str,
                      sources: frozenset[str] | set[str] | None = None
                      ) -> list[tuple[str, tuple[str, ...]]]:
        """char 作为正字时名下的异体 → ``[(异体, (标签…)), …]``。"""
        vs = self._var.get(char, {})
        return [(v, vs[v]) for v in sorted(vs)
                if sources is None or set(vs[v]) & set(sources)]

    def is_regular(self, char: str, source: str = "twedu") -> bool:
        """某来源是否把 char 当正字（名下有异体）。默认按教育部正字表。"""
        return any(source in tags for tags in self._var.get(char, {}).values())

    def is_one_to_many(self, char: str,
                       sources: frozenset[str] | set[str] | None = None) -> bool:
        """char 作为异体是否指向 ≥2 个正字（一形多正：囘→回/迴、发→發/髮）。"""
        return len(self.regulars_of(char, sources)) >= 2

    def canonical_of(self, char: str,
                     sources: frozenset[str] | set[str] | None = None) -> str | None:
        """跨书统一键：char 归到哪个正字名下。

        - 没人把它当异体 → 自身（它就是正字，或表里没它）；
        - 恰好一个正字 → 那个字；
        - 多个正字：教育部（twedu）指认的唯一那个优先；仍不唯一 → ``None``
          （一对多，要靠本书语料定，见 ``variant_ledger``）。
        """
        regs = self.regulars_of(char, sources)
        if not regs:
            return char
        if len(regs) == 1:
            return regs[0][0]
        tw = [r for r, tags in regs if "twedu" in tags]
        if len(tw) == 1:
            return tw[0]
        return None

    def variant_edge(self, a: str, b: str) -> VariantEdge:
        """a、b 的 :class:`VariantEdge`（无边时 ``tier=None``）。"""
        tags = self.sources_of(a, b)
        if not tags:
            return VariantEdge(None)
        bridge = set(tags) & BRIDGE_SOURCES
        if len(bridge) > 1:
            # local:pairkind 只是字对关系表「这对是 V」的标记，不是另一家独立字典：已有别的异体来源时不多算一家，
            # n_bridge 与套表前一致（edge_pair 等要 ≥2 家来源的口径不因套表变宽）。
            bridge.discard(_PAIRKIND_TAG)
        return VariantEdge(self.edge_tier(a, b), tags, len(bridge),
                           not (set(tags) - NEVER_SOURCES))

    def edge_tier(self, a: str, b: str) -> str | None:
        """a、b 这条边的分型**先验**：``"T1"`` 纯异体 / ``"T2"`` 互通·一对多 /
        ``"T3"`` 形近·通假·仅简繁 / ``None`` 无边。

        判据（variant_strategy.md §1.1）：
        - 只有 NEVER 来源 → T3；
        - 有 kSpecializedSemanticVariant → T2；两头都是教育部正字（兩正互通，
          后/後、鍾/鐘）→ T2；任一头一形多正 → T2；
        - 有异体来源（BRIDGE）→ T1；只有 yitizi 一家 → 仍 T1，但调用方可用
          ``sources_of`` 看到它单薄；
        - 只有简繁/整理表来源、无异体来源背书 → T3（刻本不会用的关系）。
        最终归类由本书用字账定，这里只是关系层能给的最好猜测。
        """
        tags = set(self.sources_of(a, b))
        if not tags:
            return None
        live = tags - NEVER_SOURCES
        # 没有任何异体/互通来源背书（只剩简繁、整理表、或什么都不剩）→ 刻本不会用的关系。
        # 这一条要排在「一形多正」之前：发→發/髮 也是一形多正，但那是简化合并，不是互通。
        if not (live & (BRIDGE_SOURCES | T2_SOURCES)):
            return "T3"
        if live & T2_SOURCES:
            return "T2"
        if self.is_regular(a) and self.is_regular(b):
            return "T2"
        directed = BRIDGE_SOURCES | SIMPLIFIED_SOURCES
        if self.is_one_to_many(a, directed) or self.is_one_to_many(b, directed):
            return "T2"
        return "T1"

    def __len__(self) -> int:
        """收录的字数（图的节点数）。"""
        return len(self._adj)

    def __contains__(self, char: str) -> bool:
        return char in self._adj


# ── 模块级便捷接口（懒加载单例）─────────────────────────

_GRAPH: VariantGraph | None = None


def _graph() -> VariantGraph:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = VariantGraph.load()
    return _GRAPH


def variants_of(char: str) -> list[tuple[str, tuple[str, ...]]]:
    """见 :meth:`VariantGraph.variants_of`。"""
    return _graph().variants_of(char)


def are_variants(a: str, b: str) -> bool:
    """见 :meth:`VariantGraph.are_variants`。"""
    return _graph().are_variants(a, b)


def look_alike(a: str, b: str) -> bool:
    """「形取谁说不准」类护栏用：关系图有边（`are_variants`），或这对字在字对关系表里（V 或 C 都算）。

    字对关系表把 C（纯形近／异义）的边从关系图删了，只说明两字不同义，不说明长得不像；靠「有边就拦」的护栏
    （规则 A rare_ref、lead_5b 等）要照样拦这些对，不然库首位与整理本字是 C 对、库分不开时会按整理本字放行
    （QTW 11-22：全唐文 052:11:8:11 刻 冲、库 冲 0.982／沖 0.9816，#1781 后被 rare_ref 放成 沖）。"""
    if a == b:
        return False
    from .pair_kind import pair_kind
    return _graph().are_variants(a, b) or pair_kind(a, b) is not None


def variant_group(char: str,
                  sources: frozenset[str] | set[str] | None
                  = HIGH_CONFIDENCE_SOURCES) -> set[str]:
    """见 :meth:`VariantGraph.variant_group`（默认只走高置信来源）。"""
    return _graph().variant_group(char, sources)


def regulars_of(char: str,
                sources: frozenset[str] | set[str] | None = None
                ) -> list[tuple[str, tuple[str, ...]]]:
    """见 :meth:`VariantGraph.regulars_of`。"""
    return _graph().regulars_of(char, sources)


def canonical_of(char: str,
                 sources: frozenset[str] | set[str] | None = None) -> str | None:
    """见 :meth:`VariantGraph.canonical_of`。"""
    return _graph().canonical_of(char, sources)


def edge_tier(a: str, b: str) -> str | None:
    """见 :meth:`VariantGraph.edge_tier`。"""
    return _graph().edge_tier(a, b)


def variant_edge(a: str, b: str) -> VariantEdge:
    """见 :meth:`VariantGraph.variant_edge`。"""
    return _graph().variant_edge(a, b)
