"""收尾统一概率打分器 `fuse-score/1`（2026-12-01，CV3 Q8；接口见 `doc/参考/跨板块接口.md`、产物见 `doc/3-识字/收尾产物.md`）。

一格的 3a 候选（前 `topn` 个）加一个「其他」项（真字不在候选里）一起过一次 softmax，得到这一格的分布：
各候选的 p 加 `p_other` 和为 1。每个候选的分是几项特征的加权和，权重在打分表（json）里，这里只做算术，不带任何模型。

**只看图**：输入只有 3a `MatchRec` 的候选分和 `MatchRec.agree`（近邻一致度等，Q1 线落盘）；可以用与这一格文字内容无关的
书级／库级常数（打分表、表里的库外先验 `other_shift`）。不用本格参校字、上下文、整理本对位、第四步产物。

## 打分表（`fuse-score/1`）

    {"format": "fuse-score/1", "version": "sj-0.1",
     "k": 10,                         # 近邻一致度的 k，要与 `MatchRec.agree.k` 相同，不同这一格不出
     "agree_model": "…",              # 可选：拟合时的相似度模型 sha 前 12 位；写了就要与 `agree.model` 相同
     "topn": 5,                       # 取 3a 前几个候选
     "w": {特征名: 权重},              # 候选项，特征名见 `CAND_FEATS`
     "w_other": {特征名: 权重},        # 「其他」项，特征名见 `OTHER_FEATS`
     "other_shift": 0.0,              # 库外先验平移：加在「其他」项的分上（换一本书的首见字率只改它，不用重拟）
     "calib": {"x": […], "y": […]},   # 可选：首位 p 的保序校准（分段线性，x 升序）；其余项按比例缩放、不越过首位（校准不改首位字），和仍为 1
     "labels": {…}}                   # 拟合用的标签快照（册、包或中心库 rev、cv 版本），只记录不参与计算

## 适用范围（写给读 `fuse` 的人）

- 只在 3a 有候选、且 3a 落了对得上的 `agree` 的格出；其余格没有 `fuse`，按「没有 p」走。
- 精度到不了千分之一级：`p ≥ 0.999` 不能单独当放行依据，仍要参校或护栏背书。
- 按异体族给：互为异体的候选合成一个，p 记在分高的那个字上；具体码位仍靠参校与书级习惯。
"""
from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

FORMAT = "fuse-score/1"
#: 候选项特征：截距、3a 分、对其余候选最高分的领先量、是否 3a 首位、近邻一致度、该字最近刻例余弦（只在一致度 > 0 时用）、
#: 精验里该字最高的校准后 CNN 分、覆盖分（缺了用 3a 分顶）
CAND_FEATS = ("bias", "sim", "lead", "top", "a", "nn", "cnn", "cov")
#: 「其他」项特征（格级）：截距、首位 3a 分、首位领先量、首位的一致度、各候选最近刻例余弦的最大值
OTHER_FEATS = ("bias", "sim", "lead", "a", "nn")
#: 特征的中心与尺度（只为让权重数量级相近；改了要重拟所有表，等同改格式）
_SIM0, _SIM_K = 0.9, 10.0
_NN0, _NN_K = 0.7, 3.0
_NO_RIVAL = 0.8


class FuseTable:
    """一张打分表。`sha`＝文件 sha256 前 16 位（进收尾参数指纹、写进 `fuse.src` 的版本后面由调用方决定）。"""

    def __init__(self, d: dict, sha: str = ""):
        if d.get("format") != FORMAT:
            raise ValueError(f"打分表格式不是 {FORMAT}：{d.get('format')!r}")
        self.version = str(d.get("version") or "")
        if not self.version:
            raise ValueError("打分表没有 version")
        self.k = int(d["k"])
        self.agree_model = str(d.get("agree_model") or "")
        self.topn = int(d.get("topn", 5))
        unknown = (set(d.get("w") or {}) - set(CAND_FEATS)) | (set(d.get("w_other") or {}) - set(OTHER_FEATS))
        if unknown:
            raise ValueError(f"打分表有不认识的特征：{sorted(unknown)}")
        self.w = [float((d.get("w") or {}).get(f, 0.0)) for f in CAND_FEATS]
        self.w_other = [float((d.get("w_other") or {}).get(f, 0.0)) for f in OTHER_FEATS]
        self.other_shift = float(d.get("other_shift", 0.0))
        cal = d.get("calib") or None
        if cal is not None:
            xs, ys = [float(v) for v in cal["x"]], [float(v) for v in cal["y"]]
            if len(xs) != len(ys) or len(xs) < 2 or any(b <= a for a, b in zip(xs, xs[1:])) or any(b < a for a, b in zip(ys, ys[1:])):
                raise ValueError("打分表 calib 要 x 严格升、y 不降、至少两个点")
            cal = (xs, ys)
        self.calib = cal
        self.sha = sha

    @property
    def src(self) -> str:
        """`FinalRec.fuse.src`：`fuse:<打分器格式版本>@<表版本>`。"""
        return f"fuse:{FORMAT.split('/')[1]}@{self.version}"


def file_sha(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


@lru_cache(maxsize=8)
def _load(path: str, sha: str) -> FuseTable:
    return FuseTable(json.loads(Path(path).read_text(encoding="utf-8")), sha)


def load_table(path: str | Path) -> FuseTable:
    """读打分表（按路径＋内容缓存）。"""
    return _load(str(path), file_sha(path))


@lru_cache(maxsize=1)
def _edge_variants() -> frozenset:
    """`config/hanzi/core/edges.tsv` 里 relation=variant 的字对（无向），口径同 `gates.decide_gate._is_variant`、decide-bench 打分。"""
    from ..cv_root import cv_root
    f = cv_root() / "config" / "hanzi" / "core" / "edges.tsv"
    out: set = set()
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            t = line.split("\t")
            if len(t) > 2 and t[2] == "variant" and len(t[0]) == 1 and len(t[1]) == 1:
                out.add((t[0], t[1]))
                out.add((t[1], t[0]))
    return frozenset(out)


def is_variant(a: str, b: str) -> bool:
    """两字互为异体（cv `variants` 图 ∪ 边表的 variant 边）。"""
    from ..variants import are_variants
    return a != b and ((a, b) in _edge_variants() or are_variants(a, b))


def cand_features(cands: list[tuple[str, float]], agree_cands: dict) -> tuple[list[list[float]], list[float]]:
    """候选 [(字, 3a 分)…] ＋ `agree.cands` → (每个候选的特征行, 「其他」项的特征行)。拟合脚本与收尾共用这一个函数。"""
    rows = []
    for j, (ch, s) in enumerate(cands):
        s = float(s)
        rival = max([float(x) for i, (_c, x) in enumerate(cands) if i != j] or [_NO_RIVAL])
        ag = agree_cands.get(ch) or {}
        a = min(1.0, max(0.0, float(ag.get("a") or 0.0)))
        nn = float(ag["nn"]) if a > 0 and ag.get("nn") is not None else _NN0
        cnn = float(ag["cnn"]) if ag.get("cnn") is not None else s
        cov = float(ag["cov"]) if ag.get("cov") is not None else s
        rows.append([1.0, (s - _SIM0) * _SIM_K, (s - rival) * _SIM_K, 1.0 if j == 0 else 0.0, a, (nn - _NN0) * _NN_K,
                     (cnn - _SIM0) * _SIM_K, (cov - _SIM0) * _SIM_K])
    s1 = float(cands[0][1])
    s2 = float(cands[1][1]) if len(cands) > 1 else _NO_RIVAL
    a1 = rows[0][4]
    nn_max = max(r[5] for r in rows)
    return rows, [1.0, (s1 - _SIM0) * _SIM_K, (s1 - s2) * _SIM_K, a1, nn_max]


def _interp(xs: list[float], ys: list[float], x: float) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            t = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


def score(candidates, agree: dict | None, table: FuseTable, is_variant=None) -> dict | None:
    """一格 → `{"p": {字: p}, "p_other": p, "src": …}`；出不了返回 None（没有候选、没有 `agree`、`agree.k`／模型与表对不上）。

    `candidates`：3a `MatchRec.candidates`；`agree`：`MatchRec.agree`；`is_variant(a, b)`：两字是否互为异体（给了就按异体族合并，
    p 加到排在前面的那个字上）。p 保留 6 位小数，`p_other`＝1−Σp（不小于 0）。"""
    if not candidates or not isinstance(agree, dict):
        return None
    if int(agree.get("k") or 0) != table.k:
        return None
    if table.agree_model and str(agree.get("model") or "") != table.agree_model:
        return None
    seen: set = set()
    cands = []
    for c, s in candidates:
        c = str(c)
        if c not in seen:
            seen.add(c)
            cands.append((c, float(s)))
        if len(cands) >= table.topn:
            break
    rows, orow = cand_features(cands, agree.get("cands") or {})
    z = [sum(w * x for w, x in zip(table.w, r)) for r in rows]
    z.append(sum(w * x for w, x in zip(table.w_other, orow)) + table.other_shift)
    m = max(z)
    e = [math.exp(v - m) for v in z]
    tot = sum(e)
    ps = [v / tot for v in e]
    # 异体族合并：p 加到族里排在最前（3a 分最高）的字上
    merged: list[list] = []
    for (c, _s), p in zip(cands, ps[:-1]):
        for it in merged:
            if is_variant is not None and is_variant(it[0], c):
                it[1] += p
                break
        else:
            merged.append([c, p])
    if table.calib is not None and merged:
        i = max(range(len(merged)), key=lambda k: merged[k][1])
        old = merged[i][1]
        new = min(1.0, max(0.0, _interp(table.calib[0], table.calib[1], old)))
        rest = 1.0 - old
        scale = (1.0 - new) / rest if rest > 1e-12 else 0.0
        for k, it in enumerate(merged):
            # 其余候选放大后不许越过首位（低分段首位往下压时会换首位字）；削掉的部分落到 p_other
            it[1] = new if k == i else min(it[1] * scale, max(0.0, new - 1e-6))
    p = {c: round(v, 6) for c, v in merged}
    return {"p": p, "p_other": round(max(0.0, 1.0 - sum(p.values())), 6), "src": table.src}
