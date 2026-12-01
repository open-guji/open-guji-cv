"""3a 近邻一致度（2026-12-01，CV3 Q1「提高 3a 自动判 same 覆盖率」第三期）。

## 做什么

匹配器把一格判成 unsure，多数时候首位字其实是对的，只是够不到单对门槛（融合分 ≥ 0.996）。这里再看一条独立证据：
**这格在整库 CNN 嵌入里最近的 k 个刻例是不是全是首位字**（近邻一致度）。首位字融合分够高、领先次优异字够多、
近邻全是它、它又不在形近字组登记表里，就升成 same（`via="agree:<一致度>"`，判决层规则 `glyph_rules.rule_agree`）。

dev 册实页（留出本册刻例，各 24 页）：史記 20＋30 same 覆盖 23.4→50.9%、判错 2→2；全唐文 014＋020 60.0→76.9%、判错 0→0；
库外模拟误认各多 1–2 格。不排除形近字组成员时多放的错几乎全是 曰/日、官/宫、子/丁（那些归 3b 判）。
数据与脚本：ai-team `domain/CV/CV3/Q1-3a-same覆盖率-2026-11-30/第二期-dev册/`。

## 口径（与 Q8 收尾打分器共用，改了要通知 Q8）

- 近邻：刻本库（不含 `font:` 字体域）、摘掉本格自己的行（`exclude_self` 同一把尺子）、CNN 原始余弦（不过校准表）前 k 名。
- 某字的一致度 a＝前 k 名里是该字的个数 ÷ min(k, 该字刻例数)，封顶 1。只折 己已巳、日曰（图上分不开）。
- 证据落 `MatchRec.agree`＝`{k, model, cands: {字: {a, nn, n, cnn, cov}}}`：只写候选前 `top_n` 个字；
  `nn`＝该字最近刻例的原始余弦，`n`＝摘掉本格后该字刻例数，`cnn`／`cov`＝精验里该字各刻例的最高校准后 CNN 分／覆盖分
  （没走融合时没有 `cov`；精验没碰到的字没有这两项）。
- `agree.k` 与匹配器的 `knn_k` 无关：`knn_k` 是 HOG 特征取前几名进精验（再经 `knn_per_char` 限额），本模块的近邻另算，
  是这格的 CNN 嵌入对**整个刻本库**的余弦排序，取前 `agree.k`（缺省 10）。`knn_k` 是 8 还是 15 都不影响 a、nn、n。
- `a`、`nn`、`n` 按整库刻例算；`cnn`、`cov` 只来自本次精验碰过的那一批刻例（受 `knn_k`／`knn_per_char`／`font_tier` 影响）。

## 换库后的重算范围

近邻是对整个刻本库算的，所以带 `agree` 记录的格依赖整库：manager `recheck --glyph-diff`（manager #1451）在刻本库任何一条刻例变了时，
把带 `agree` 的格全部点名重算。开了 `agree` 的书换库后要重算的格比不开时多得多，按书开之前要把这笔账算进去。

## 指纹

本模块不进 `glyph_match` 的 `code_deps`；开着的书靠参数 `agree_sha`（本模块代码哈希＋形近字组登记表哈希）判过期。
没开（缺省）的书：`agree`／`agree_sha` 不进参数 dump、`MatchRec.agree` 不落盘，产物逐字节不变。要先开 `sim_model`。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

FONT_PREFIX = "font:"
_FOLD = {c: g[0] for g in ("己已巳", "日曰") for c in g}
AGREE_CODE_MODS = ("open_guji_cv.steps.glyph_agree",)


def fold(ch: str) -> str:
    return _FOLD.get(ch, ch)


@dataclass(frozen=True)
class AgreeConfig:
    k: int = 10
    """看前几名近邻。"""
    fuse: float = 0.98
    """升档：首位字的匹配分（候选池首位的分）下限。"""
    a: float = 1.0
    """升档：首位字近邻一致度下限。"""
    margin: float = 0.02
    """升档：首位字比次优异字的分高出多少（没有异字候选时次优按 0.85 算，同共识升档）。"""
    promote: bool = True
    """False＝只落证据、不升档（给收尾打分器攒特征用）。"""
    skip_groups: bool = True
    """首位字在形近字组登记表（`config/near_groups/v2.json`）里就不升。"""
    top_n: int = 5
    """证据写候选前几个字。"""

    @classmethod
    def from_any(cls, v) -> "AgreeConfig | None":
        if v in (None, False):
            return None
        d = {} if v is True else dict(v)
        bad = set(d) - {f.name for f in fields(cls)}
        if bad:
            raise ValueError(f"glyph_match.agree 不认识的键：{sorted(bad)}")
        return cls(**d)


def _registry_file() -> Path:
    from ..groups import near_registry
    return Path(near_registry.load().path)


def group_chars() -> frozenset[str]:
    """形近字组登记表里出现过的全部字（各类型的组都算）。"""
    from ..groups import near_registry
    return frozenset(c for g in near_registry.load().groups.values() for c in g.chars)


def agree_fingerprint(v) -> str:
    """开着 `agree` 时进参数指纹的值；没开返回空串。"""
    cfg = AgreeConfig.from_any(v)
    if cfg is None:
        return ""
    from .glyph_stages import _code_sha
    out = _code_sha(*AGREE_CODE_MODS)
    if cfg.skip_groups:
        out += ":" + hashlib.sha256(_registry_file().read_bytes()).hexdigest()[:16]
    return out


def _tracing(verifier):
    """让精验器把一格里逐对的 (库行, 校准后 CNN 分, 融合分) 记下来。不改它的返回值。

    `font_tier` 的刻本子库是整库匹配器的浅拷贝，两边共用同一个精验器对象，所以换的是对象的类而不是匹配器上的引用。"""
    cls = type(verifier)
    if getattr(cls, "_agree_trace", False):
        return verifier

    class Tracing(cls):  # type: ignore[misc, valid-type]
        _agree_trace = True

        def __call__(self, a, b, **kw):
            v = cls.__call__(self, a, b, **kw)
            log = getattr(self, "_agree_log", None)
            if log is not None:
                log.append((self._row.get(id(b)), self.score(a, b), float(v.f1)))
            return v

    Tracing.__name__, Tracing.__qualname__ = cls.__name__, cls.__qualname__
    verifier.__class__ = Tracing
    return verifier


class AgreeProbe:
    """绑定整库匹配器（要开着 `sim_model`）。整库嵌入用精验器已经算好的那份。"""

    def __init__(self, matcher, cfg: AgreeConfig):
        from ..clustering.sim_cnn import embed, model_sha256
        v = getattr(matcher, "_verify", None)
        if not hasattr(v, "net"):
            raise ValueError("glyph_match.agree 要先开 sim_model（近邻一致度用整库 CNN 嵌入）")
        self.cfg, self._m, self._v, self._embed = cfg, matcher, _tracing(v), embed
        self._fused = v.cfg.fuse == "mean"
        self._model = model_sha256(v.cfg.path)[:12]
        self._rows = np.array([j for j, iid in enumerate(matcher._ids) if not str(iid).startswith(FONT_PREFIX)], dtype=int)
        self._E = v._lib()[self._rows]
        self._chars_all = [fold(c) for c in matcher._chars]
        self._chars = np.array([self._chars_all[j] for j in self._rows], dtype=object)
        self._pos = {int(j): k for k, j in enumerate(self._rows)}
        self._of: dict[str, np.ndarray] = {}
        for k, c in enumerate(self._chars):
            self._of.setdefault(c, []).append(k)        # type: ignore[union-attr]
        self._of = {c: np.array(r, dtype=int) for c, r in self._of.items()}
        self.blocked = group_chars() if cfg.skip_groups else frozenset()

    def begin(self) -> None:
        """一格开查之前调：清逐对记录。"""
        self._v._agree_log = []

    def evidence(self, m, norm: np.ndarray, exclude_id: str | None) -> dict | None:
        """匹配器刚查完这一格时调（在候选试切之前）。没有候选返回 None。"""
        log, self._v._agree_log = (getattr(self._v, "_agree_log", None) or []), None
        cands = [c for c, _ in (m.candidates or [])]
        if not cands:
            return None
        per: dict[str, list[float]] = {}
        for j, s, f in log:
            if j is None:
                continue
            c = self._chars_all[j]
            d = per.setdefault(c, [-1.0, -1.0])
            d[0] = max(d[0], s)
            d[1] = max(d[1], 2 * f - s if self._fused else -1.0)
        sims = self._E @ self._embed(self._v.net, [norm])[0]
        ex = [self._pos[j] for j in (self._m._same_cell_rows(exclude_id) if exclude_id is not None else ()) if j in self._pos]
        if ex:
            sims[ex] = -9.0
        k = min(self.cfg.k, len(sims))
        top = np.argpartition(-sims, k - 1)[:k] if k else np.zeros(0, int)
        near = [self._chars[j] for j in top]
        exs = set(ex)
        out: dict[str, dict] = {}
        for c in cands:
            fc = fold(c)
            if fc in out or len(out) >= self.cfg.top_n:
                continue
            rows = self._of.get(fc)
            n = 0 if rows is None else len(rows) - (sum(int(r) in exs for r in rows) if exs else 0)
            e: dict = {"a": round(min(1.0, sum(x == fc for x in near) / min(self.cfg.k, max(n, 1))), 3) if n else 0.0,
                       "nn": round(float(sims[rows].max()), 4) if n else None, "n": n}
            p = per.get(fc)
            if p is not None:
                e["cnn"] = round(p[0], 4)
                if self._fused:
                    e["cov"] = round(p[1], 4)
            out[fc] = e
        return {"k": self.cfg.k, "model": self._model, "cands": out}

    def promote(self, m, ev: dict | None) -> tuple[str, float] | None:
        """能不能升 same：返回 (字, 一致度) 或 None。只看匹配器结果与证据，前提（unsure、无护栏、非借库降档）由规则管。"""
        cfg = self.cfg
        if not cfg.promote or not ev or not m.candidates:
            return None
        top, score = m.candidates[0]
        if score < cfg.fuse or top in self.blocked:
            return None
        ft = fold(top)
        nxt = max((v for c, v in m.candidates[1:] if fold(c) != ft), default=0.85)
        if score - nxt < cfg.margin:
            return None
        e = ev["cands"].get(ft)
        if not e or e["a"] < cfg.a:
            return None
        return top, e["a"]
