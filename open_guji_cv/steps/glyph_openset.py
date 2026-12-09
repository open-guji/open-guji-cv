"""3a 库外反证 `glyph_match.open_set`（2026-12-01，CV3 Q2）。

## 为什么

库里没有的字，3a 会被库里的形近字认走（已→巴、而→面、志→忘、之→乏）。`read-3a-openset`（把金标字整个字头从库里摘掉后
重查库重判）量出这类误认八成以上走共识升档，形近护栏表拦不住（对家不在表里；`consensus_family_guard: top` 只把殿本非异体
误认 93→79，还掉 1.8 点覆盖）。库只认得库里有的字，认不出「这是个库外字」；3c 的 r5 全字表向量（约 10.2 万字的字体模板）
认得。

## 做什么

判了 same 的格（含共识／近形／agree 升档来的），把字块图过 r5，对全字表模板取余弦：
`lead` = 库里**没有**的字里最高的余弦 − 被认成的那个字的余弦。`lead` 大＝图更像某个库外字。
证据落 `MatchRec.open_set = {model, claim, s_claim, oos: [字, 分], lead}`。`enforce: true` 且 `lead > 阈` 时这格降 unsure、
`guard=OPENSET_GUARD`（"open_set"），证据里加 `demoted: true`，被认成的字留在候选里，库外首位字补进候选末尾
（候选是 (字, 分) 二元组、没有来源栏，来源记在 `open_set.cand_added`）；`enforce: false`（缺省）只落证据、不改判决（影子）。

「库里有没有」按匹配器整库的刻本条目算（不含字体域），己已巳、日曰 折成一组。异体同形（刋刊、別别）r5 也分不开，
`lead` 接近 0，不归这里管。**被认成的字的异体（`variant_set`＝`variants.are_variants` 直接边）不当库外反证**：库按异体码位收刻例、正字不在库时
（全唐文 㫖／旨），图自然更像正字的字体模板，那不是认错；跳过的字比 `oos` 更像时另记 `oos_var`。

## 量出来的（三书人裁分片，`read-3a-openset` 口径，阈 0.03）

非异体的库外误认拦掉：殿本 89/94、全唐文 86/112、史記 13/24；库内判对的 same 误降：2.2%、0、0.6%。
史記长尾字（库内 ≤5 例）r5 首位只有 52%（常见字 86%），效果打折。数据与脚本见 ai-team `domain/CV/CV3/`（Q2）。

## 开 `enforce` 之前（Book 反馈 B6，CV3 2026-12-05）

整册上它救回的格很少，而「库里收的是异体形、字体里只有正字」的字会被整批误降（史記 𢎞→弘 3/3、玉→𤣩 4/4）。开之前按序做：
1. `enforce: false`（影子）跑整册，`scripts/openset_shadow_report.py <book> --pages …` 看「会降／误降／救回／净收益」，净收益不为正别开；
2. 没有整册产物时先跑 `scripts/openset_lib_probe.py <glyph.db>`（字形库人裁实例当判对的 same 格）：`suspect` 里 `loose=true` 的对
   就是缺笔形（避讳）、偏旁形一族，补关系边（`config/variants/local_edges.json`，local:keben，须刻本实证）后再开；
3. `loose=false` 的 suspect 先看图（多半是库里标错或真库外字），别补边。
已补：𢎞↔弘、𤣥↔玄（避讳缺笔）、𤣩↔玉（偏旁形）。有别的避讳字（胤、禎、曆→厤 等）的书先照第 2 步探一遍。

## 指纹

缺省关，不进参数 dump，各书产物逐字节不变。开了：`open_set_sha`＝本模块代码哈希＋r5 权重与全字表向量包版本，进参数指纹。
"""
from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np

FONT_PREFIX = "font:"
_FOLD = {c: g[0] for g in ("己已巳", "日曰") for c in g}
OPENSET_CODE_MODS = ("open_guji_cv.steps.glyph_openset", "open_guji_cv.variants")
#: 降档时写进 `MatchRec.guard` 的值。独立值（2026-12-01 CV4 殿本 01 回放：复用 never_match 时铁证通道照放、拦不住）。
#: 意思是「3a 这个字不可信」：第四步关掉依赖 3a 字的通道，参校类通道在参校字≠`open_set.claim` 时照放（跨板块接口第十一节）。
OPENSET_GUARD = "open_set"


def fold(ch: str) -> str:
    return _FOLD.get(ch, ch)


@dataclass(frozen=True)
class OpenSetConfig:
    lead: float = 0.03
    """`lead` 超过它算「更像库外字」。"""
    enforce: bool = False
    """true：超阈的 same 降 unsure（guard=open_set）；false：只落证据。"""

    @classmethod
    def from_any(cls, v) -> "OpenSetConfig | None":
        if v is None or v is False:
            return None
        if v is True:
            return cls()
        if isinstance(v, dict):
            known = {f.name for f in fields(cls)}
            bad = set(v) - known
            if bad:
                raise ValueError(f"glyph_match.open_set 不认识的键：{sorted(bad)}（只认 {sorted(known)}）")
            return cls(lead=float(v.get("lead", 0.03)), enforce=bool(v.get("enforce", False)))
        raise TypeError(f"glyph_match.open_set 不认识的写法：{v!r}")


def openset_fingerprint(v) -> str:
    """开着 `open_set` 时进参数指纹的值；没开返回空串。"""
    if OpenSetConfig.from_any(v) is None:
        return ""
    from .glyph_candidate import model_version
    from .glyph_stages import _code_sha
    return f"{_code_sha(*OPENSET_CODE_MODS)}:{model_version()}"


def lib_mask(pack_chars, lib_chars) -> np.ndarray:
    """全字表逐字：这个字（按折叠组）库里有没有刻本条目。纯函数。"""
    have = {fold(c) for c in lib_chars}
    return np.array([fold(c) in have for c in pack_chars], dtype=bool)


def lead_of(sims: np.ndarray, in_lib: np.ndarray, j_claim: int, chars, skip=()) -> dict:
    """一格对全字表的余弦 `sims` → `{s_claim, oos: [字, 分], lead}`。纯函数，测试直接调。

    `skip`：全字表下标，这些字不当库外反证（被认成的字的异体）。跳过的字里若有比 `oos` 更像的，另记 `oos_var: [字, 分]`。"""
    s = float(sims[j_claim])
    o = np.where(in_lib, -np.inf, sims)
    var = None
    skip = [i for i in skip if np.isfinite(o[i])]
    if skip:
        k = max(skip, key=lambda i: o[i])
        var = [chars[k], round(float(o[k]), 4)]
        o[skip] = -np.inf
    j = int(o.argmax())
    if not np.isfinite(o[j]):                       # 全字表的字库里都有（只在玩具库出现）
        out = {"s_claim": round(s, 4), "oos": None, "lead": None}
    else:
        out = {"s_claim": round(s, 4), "oos": [chars[j], round(float(o[j]), 4)], "lead": round(float(o[j]) - s, 4)}
    if var and (out["oos"] is None or var[1] > out["oos"][1]):
        out["oos_var"] = var
    return out


_VAR: dict[str, frozenset] = {}


def variant_graph_fingerprint() -> str:
    """`config/variants/variants.json` 的语料指纹（算法同 `SeedAdmitParams.variant_graph_fingerprint`）。"""
    from ..variants import DEFAULT_VARIANTS_JSON
    from .context_decide import corpus_fingerprint
    return corpus_fingerprint([str(DEFAULT_VARIANTS_JSON)])


def variant_set(c: str) -> frozenset:
    """c 的异体（`open_guji_cv.variants.are_variants` 的直接边，`config/variants/variants.json`；不做族闭包。CV0 12-01 定，
    第四步比参校字用同一张表）。不含 c 自己。只给 open_set 判定用，相似度口径不折叠。"""
    if c not in _VAR:
        from ..variants import are_variants, variants_of
        _VAR[c] = frozenset(b for b, _ in variants_of(c) if b != c and are_variants(c, b)) if c else frozenset()
    return _VAR[c]


def same_variant(a: str | None, b: str | None) -> bool:
    """a、b 按 open_set 的口径算不算同一个字：折叠组相同，或 `are_variants`。"""
    if not a or not b:
        return False
    return fold(a) == fold(b) or b in variant_set(a) or a in variant_set(b)


class OpenSetProbe:
    """按（匹配器, 配置）建一份：r5 网络、全字表模板矩阵、库内字掩码。"""

    def __init__(self, matcher, cfg: OpenSetConfig):
        from .glyph_candidate import _load, model_version
        self.cfg = cfg
        L = _load()
        self._cnn, self._mat, self._chars, self._index = L["cnn"], L["mat"], L["chars"], L["index"]
        self.model = model_version()
        full = getattr(matcher, "_full", matcher)
        self._in_lib = lib_mask(self._chars, (c for i, c in zip(full._ids, full._chars)
                                              if not str(i).startswith(FONT_PREFIX)))

    def evidence(self, char: str | None, norm: np.ndarray, absent: str | None = None) -> dict | None:
        """被认成 `char` 的这一格的库外反证；`char` 不在全字表（PUA 等）返回 None。

        `absent`：评测的库外模拟用——把这个字（折叠组）当成库里没有（`scripts/eval_match_bench.py --openset`）。产线不传。"""
        j = self._index.get(char) if char else None
        if j is None:
            return None
        e = self._cnn.embed([norm])
        if not len(e):
            return None
        in_lib = self._in_lib
        if absent:
            k = fold(absent)
            in_lib = in_lib.copy()
            in_lib[[i for c, i in self._index.items() if fold(c) == k]] = False
        skip = [i for i in (self._index.get(c) for c in variant_set(char)) if i is not None]
        return {"model": self.model, "claim": char, **lead_of(self._mat @ e[0], in_lib, j, self._chars, skip)}

    def settle(self, verdict: str, char: str | None, cov: float, cands, norm: np.ndarray, max_candidates: int,
               absent: str | None = None):
        """所有升档之后调：→ (verdict, guard 或 None＝不改, char, cands, 证据)。只看最终判 same 的格；
        `enforce` 且超阈时降 unsure，被认成的字留在候选首位，库外首位字补进候选末尾。"""
        if verdict != "same":
            return verdict, None, char, cands, None
        ev = self.evidence(char, norm, absent)
        if not self.rejects(ev):
            return verdict, None, char, cands, ev
        cands = list(cands)
        if not any(c == char for c, _ in cands):
            cands.insert(0, (char, float(cov)))
        ev = {**ev, "demoted": True}
        if not any(c == ev["oos"][0] for c, _ in cands):
            cands = cands[:max(max_candidates - 1, 0)] + [(ev["oos"][0], 0.0)]
            ev["cand_added"] = ev["oos"][0]
        return "unsure", OPENSET_GUARD, None, cands, ev

    def rejects(self, ev: dict | None) -> bool:
        return bool(self.cfg.enforce and ev and ev.get("lead") is not None and ev["lead"] > self.cfg.lead)
