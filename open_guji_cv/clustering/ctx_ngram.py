"""4b 的语料计数模型：同样的左右邻字下，全库里写的是形近字组里的哪一个字。

底子是 book-text `scripts/layered_lm/` 分层模型的通用层，压成一个随模型表分发的索引（`models/ctx_ngram_v1/index.npz`，
建法见 `scripts/ctx_ngram/`）。只管登记的形近字组（37 组）；不看图，不读本册定字结果。

- 键：字组 × 上下文（左 1、右 1、左 1 右 1、左 2、右 2）× 邻字（归一异体后）；值：组内各字的次数（对数量化）。
  总次数不足 `min_count` 的键不收。
- 建索引时剔除了登记作品（`works`）的全部版本，所以对这些书，把握里不含同一作品别本和本册旧稿。
  不在 `works` 里的书照样能算，只是可能含同作品别本，产物里记 `self_excluded=False`。
- 把握＝条件逻辑回归：各上下文对「该字相对组内平时占比」的对数增益加权求和。
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

REL_PATH = "models/ctx_ngram_v1/index.npz"
MISSING = "□"          # 邻格没有字：用到它的上下文不算
N_CTX = 6              # 上下文种数，含第 0 种「无上下文」（组内平时占比）
MAX_CHARS = 4          # 一组最多几个字
Q_SCALE = 16.0         # 计数量化：round(16·log2(1+n))
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Opinion:
    """一格一组的意见。"""
    group: str                         # 组内各字，如「己已巳」
    char: str                          # 上下文选的字
    p: float                           # 对它的把握（组内归一）
    probs: tuple[float, ...]           # 组内各字的把握，与 `group` 同序
    seen: tuple[int, ...]              # 最长的有计数的上下文里各字的次数（约数）
    ctx: str                           # 那个上下文，如「如？山」


def encode_keys(g, kind, a, b):
    """与 `scripts/ctx_ngram/build_index.cpp` 同一布局：字组｜上下文种类 3 位｜甲字 18 位｜乙字 18 位。"""
    return (((g << 3 | kind) << 18 | a) << 18) | b


def quantize(counts: np.ndarray) -> np.ndarray:
    return np.minimum(255, np.round(Q_SCALE * np.log2(1.0 + counts))).astype(np.uint8)


def features(n: np.ndarray, size: int) -> np.ndarray:
    """`n`：[上下文种类, 组内各字] 的次数 → [组内各字, 特征]。"""
    n = n[:, :size].astype(np.float64)
    p0 = (n[0] + 2.0 / size) / (n[0].sum() + 2.0)
    gain = np.log((n[1:] + p0) / (n[1:].sum(1, keepdims=True) + 1.0)) - np.log(p0)
    return np.vstack([np.log(p0)[None], gain]).T


class CtxNgram:
    def __init__(self, path: Path):
        with np.load(path) as z:
            meta = json.loads(bytes(z["meta"]).decode("utf-8"))
            delta, q = z["delta"], z["counts"]
            self.fold = {int(a): int(b) for a, b in z["fold"]}
        self.keys = np.cumsum(np.ascontiguousarray(delta.T).view("<u8").ravel(), dtype=np.uint64)
        self.q = np.ascontiguousarray(q.T)
        self.groups: list[str] = meta["groups"]
        self.weights = np.array(meta["weights"], np.float64)
        self.works = frozenset(meta["works"])
        self.version: str = meta["version"]
        self.of = {c: i for i, g in enumerate(self.groups) for c in g}

    def _f(self, c: str) -> int | None:
        if len(c) != 1 or c == MISSING:
            return None
        return self.fold.get(ord(c), ord(c))

    def groups_of(self, chars) -> list[int]:
        """这些字落在哪几组，保序去重。"""
        return list(dict.fromkeys(self.of[c] for c in chars if c in self.of))

    def counts(self, g: int, left: str, right: str) -> np.ndarray:
        """[上下文种类, 组内各字] 的次数；查不到、或上下文里有缺字的为 0。"""
        l1 = self._f(left[-1:])
        l2 = self._f(left[-2:-1])
        r1 = self._f(right[:1])
        r2 = self._f(right[1:2])
        ctx = [(0, 0), (l1, 0), (r1, 0), (l1, r1), (l2, l1), (r1, r2)]
        out = np.zeros((N_CTX, MAX_CHARS))
        for kind, (a, b) in enumerate(ctx):
            if a is None or b is None:
                continue
            k = np.uint64(encode_keys(g, kind, a, b))
            i = int(np.searchsorted(self.keys, k))
            if i < len(self.keys) and self.keys[i] == k:
                out[kind] = np.exp2(self.q[i] / Q_SCALE) - 1.0
        return out

    def judge(self, g: int, left: str, right: str) -> Opinion:
        """`left`、`right`：本格前后的字（阅读顺序，不含本格）。"""
        name = self.groups[g]
        n = self.counts(g, left, right)
        z = features(n, len(name)) @ self.weights
        p = np.exp(z - z.max())
        p /= p.sum()
        best = int(p.argmax())
        shown = {3: left[-1:] + "？" + right[:1], 4: left[-2:] + "？", 5: "？" + right[:2], 1: left[-1:] + "？", 2: "？" + right[:1]}
        kind = next((k for k in (3, 4, 5, 1, 2) if n[k].sum() > 0), None)
        seen = n[kind][:len(name)] if kind else np.zeros(len(name))
        return Opinion(name, name[best], float(p[best]), tuple(float(x) for x in p),
                       tuple(int(round(x)) for x in seen), shown[kind] if kind else "")


def index_path() -> Path:
    from ..cv_root import cv_root
    return cv_root() / REL_PATH


@lru_cache(maxsize=1)
def _load(p: Path) -> CtxNgram:
    return CtxNgram(p)


@lru_cache(maxsize=1)
def _version(p: Path) -> str:
    from ..core.model_pack import _sha_cached
    return f"ctx_ngram@{_sha_cached(p)[:12]}"


def shared() -> CtxNgram | None:
    """进程内单例；索引没取回返回 None（不缓存：起跑前会自动取回，取回后同一进程要能用上）。"""
    p = index_path()
    if not p.is_file():
        _log.warning("4b 语料计数索引没取回（%s）：先 `guji model fetch`", REL_PATH)
        return None
    return _load(p)


def model_version() -> str:
    """索引内容摘要，进参数指纹：索引换了，产物才过期。没取回时不缓存，同 `shared`。"""
    p = index_path()
    return _version(p) if p.is_file() else "ctx_ngram@missing"
