"""3a 匹配器外包的几层：按页合批、每字限额、CNN 精验、行元信息、刻本先查再查字体域（2027-01-01 从 `glyph_match.py` 搬出，纯搬家）。

都不改缓存里的那份整库匹配器：浅拷贝后只换要换的属性。老的 import 路径 `steps.glyph_match` 照旧能用（那边再导出）。"""

from __future__ import annotations

import hashlib
import logging
import os
import time

import numpy as np

from .glyph_rules import _family_chars

log = logging.getLogger("open_guji_cv.steps.glyph_match")      # 日志名不随搬家变


class _PageBatch:
    """`batch_knn`：包住匹配器，按本页查询顺序每 `CHUNK` 个做一次「查询特征 × 整库特征」矩阵乘，
    逐格判时把现成的那一行相似度递给 `GlyphMatcher.match(sims=…)`。查询按归一图内容（sha1）认，
    认不出的（不该有）照旧逐格算。其余属性原样转给被包的匹配器。"""
    CHUNK = 64

    def __init__(self, matcher, norms: list[np.ndarray]):
        self._m = matcher
        self._norms = norms
        self._idx: dict[bytes, int] = {}
        for i, n in enumerate(norms):
            self._idx.setdefault(self._key(n), i)
        self._feats: dict[int, np.ndarray] = {}
        self._c0 = -1
        self._S: np.ndarray | None = None

    @staticmethod
    def _key(norm: np.ndarray) -> bytes:
        return hashlib.sha1(repr((norm.shape, norm.dtype.str)).encode() + norm.tobytes()).digest()

    def __getattr__(self, name):
        return getattr(self._m, name)

    def _feat(self, i: int) -> np.ndarray:
        f = self._feats.get(i)
        if f is None:
            f = np.asarray(self._m._feature.extract(self._norms[i][None, ...])[0], dtype=np.float32)
            self._feats[i] = f
        return f

    def match(self, norm: np.ndarray, **kw):
        i = self._idx.get(self._key(norm))
        if i is None:
            return self._m.match(norm, **kw)
        F = self._m.library_matrix()
        if F.ndim != 2 or not F.shape[0]:      # 库是空的（新书刻本库还没有字）：没有可合批的，逐格判
            return self._m.match(norm, **kw)
        c0 = i - i % self.CHUNK
        if c0 != self._c0:
            t0 = time.monotonic()
            Q = np.stack([self._feat(j) for j in range(c0, min(c0 + self.CHUNK, len(self._norms)))])
            self._S = Q @ F.T
            self._c0 = c0
            if kw.get("deadline") is not None:      # 这一块的矩阵乘是 64 格共用的，不算进这一格的预算
                kw["deadline"] += time.monotonic() - t0
        return self._m.match(norm, feat=self._feat(i), sims=self._S[i - c0], **kw)


FONT_PREFIX = "font:"
_SUBSETS: dict[int, tuple] = {}


_CAPPED: dict = {}


def _with_knn_cap(matcher, per_char: int, per_char_top: int):
    """`knn_per_char`：缓存匹配器的浅拷贝，只设 kNN 每字限额（不改缓存里那份）。"""
    import copy
    k = (id(matcher), per_char, per_char_top)
    hit = _CAPPED.get(k)
    if hit is not None and hit[0] is matcher:
        return hit[1]
    g = copy.copy(matcher)
    g.per_char = int(per_char)
    g.per_char_top = int(per_char_top)
    _CAPPED.clear()
    _CAPPED[k] = (matcher, g)
    return g


_SIM: dict = {}


def _with_sim_model(matcher, cfg):
    """`sim_model`：缓存匹配器的浅拷贝，精验换成 CNN 逐对相似度（`clustering.sim_cnn.CnnVerifier`）。
    整库嵌入只算一次（按 (原匹配器, 配置) 缓存，只留最近一份）；不改缓存里那份。"""
    import copy
    from ..clustering.sim_cnn import CnnVerifier, SimModelConfig
    c = SimModelConfig.from_any(cfg)
    k = (id(matcher), c)
    hit = _SIM.get(k)
    if hit is not None and hit[0] is matcher:
        return hit[1]
    g = copy.copy(matcher)
    g._verify = CnnVerifier(c, matcher._patches)
    from ..clustering.lib_emb_cache import install
    install(g._verify, c.path)             # 整库嵌入走盘缓存（同库同权重第二次起不重算，结果逐位相同）
    g.verify_method = "cnn"
    _SIM.clear()
    _SIM[k] = (matcher, g)
    return g


def _attach_row_meta(matcher, p) -> None:
    """给匹配器装上每条刻例的 (u, cell_now)（`evidence.u`／来源事件的 u／`evidence.cell_now`）；按库指纹只装一次。"""
    key = (str(p.db_path), p.db_fingerprint)
    if getattr(matcher, "_row_meta_key", None) == key:
        return
    from ..clustering.match import row_meta_from_db
    from ..feedback.cell_identity import event_uids
    matcher.row_meta = row_meta_from_db(p.db_path, event_uids())
    matcher.machine_rows = _machine_rows(p.db_path)
    matcher.img_self_kept = []
    matcher._row_meta_key = key


def _img_self_report(matcher, page: int) -> None:
    """本页按图摘自证的命中：日志一行；设了环境变量 `GUJI_IMG_SELF_DUMP=<路径>` 时每条追加一行 json（回放量数／给 GM2 的清单用）。"""
    hits = getattr(matcher, "img_self_kept", None)
    if not hits:
        return
    n_ex = sum(1 for h in hits if h[2] == "excluded")
    n_hu = sum(1 for h in hits if h[2] == "excluded_human")
    log.info("glyph_match p%s: 按图摘自证 摘 %d 条机器刻例、%d 条用户点过的同图刻例，留 %d 条", page, n_ex, n_hu, len(hits) - n_ex - n_hu)
    path = os.environ.get("GUJI_IMG_SELF_DUMP")
    if path:
        import json
        with open(path, "a", encoding="utf-8") as fh:
            for cell, row, tag in hits:
                fh.write(json.dumps({"page": page, "cell": cell, "row": row, "tag": tag}, ensure_ascii=False) + "\n")
    hits.clear()


def _machine_rows(db_path) -> "frozenset | None":
    """库里机器／AI 来的刻例号（来源现算 `glyph_signals.origin_of` ∈ auto／ai）；按图摘自证只摘这些（用户点过的、来源不明的不摘）。
    读不到库／表＝None（不摘，与改前逐位相同）。"""
    import sqlite3
    from pathlib import Path

    from .glyph_signals import origin_of
    if not db_path or not Path(str(db_path)).exists():
        return None
    out = set()
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as c:
            for iid, prov, ev in c.execute("SELECT instance_id, provenance, evidence FROM admissions"):
                if origin_of(prov, ev) in ("auto", "ai"):
                    out.add(str(iid))
    except sqlite3.Error:
        return None
    return frozenset(out)


def _keben_subset(matcher):
    """整库匹配器里刻本那部分（id 不以 `font:` 起头）组成的匹配器，`font_tier` 用。

    浅拷贝原匹配器（配置、护栏、近形决胜原样），只换装库的几张表；特征矩阵抽成一份连续的（殿本 1.8 万条约
    130 MB），归一图与特征行是原匹配器那几行本身，不复制。按原匹配器对象缓存，fork 出的 worker 共用主进程建的那份。"""
    import copy
    hit = _SUBSETS.get(id(matcher))
    if hit is not None and hit[0] is matcher:
        return hit[1]
    rows = [j for j, iid in enumerate(matcher._ids) if not str(iid).startswith("font:")]
    sub = copy.copy(matcher)
    sub._ids = [matcher._ids[j] for j in rows]
    sub._chars = [matcher._chars[j] for j in rows]
    sub._patches = [matcher._patches[j] for j in rows]
    sub._feats = [matcher._feats[j] for j in rows]
    sub._F = np.ascontiguousarray(matcher.library_matrix()[rows]) if rows else None
    sub._char_set = set(sub._chars)
    sub._rows_of = None
    sub._cell_index = None
    sub._cell_index_n = -1
    n_of: dict[str, int] = {}
    for c in sub._chars:
        n_of[c] = n_of.get(c, 0) + 1
    sub.n_keben = n_of
    _SUBSETS.clear()                       # 只留最近一个库状态（同 seeding._MATCHER_CACHE）
    _SUBSETS[id(matcher)] = (matcher, sub)
    return sub


class _FontTier:
    """`font_tier`：先查刻本库，命中弱再查整库（见 `GlyphMatchParams.font_tier`）。其余属性转给整库匹配器。"""

    def __init__(self, full, sub, rule: dict):
        self._full = full
        self._sub = sub
        self._rule = rule
        self._n_of = getattr(sub, "n_keben", {})          # 包了 _PageBatch 也取得到（它把属性转给被包的）
        self.n_query = 0
        self.n_full = 0

    @staticmethod
    def rule(cfg) -> dict | None:
        if cfg is None or cfg is False:
            return None
        d = {"cov": 0.98, "margin": 0.03, "min_n": 0, "family": True, "family_fp": None}
        if isinstance(cfg, dict):
            unknown = set(cfg) - set(d)
            if unknown:
                raise ValueError(f"font_tier 不认识的键：{sorted(unknown)}")
            d.update(cfg)
        return d

    def __getattr__(self, name):
        return getattr(self._full, name)

    def strong(self, m) -> bool:
        """刻本库这一结果够不够用（够用就不查字体域）。"""
        if m.guard is not None or not m.candidates:
            return False
        top, cov = m.candidates[0]
        if self._rule["family"] and top in _family_chars():
            return False
        if self._rule["min_n"] > 0 and self._n_of.get(top, 0) < self._rule["min_n"]:
            return False
        if m.verdict == "same":
            return True
        if m.verdict != "unsure" or self._rule["cov"] is None or cov < self._rule["cov"]:
            return False
        nxt = next((v for c, v in m.candidates[1:] if c != top), None)
        return cov - (nxt if nxt is not None else 0.85) >= self._rule["margin"]

    def match(self, norm, **kw):
        self.n_query += 1
        m = self._sub.match(norm, **kw)
        if self.strong(m):
            return m
        self.n_full += 1
        kw.pop("feat", None)
        kw.pop("sims", None)
        return self._full.match(norm, **kw)
