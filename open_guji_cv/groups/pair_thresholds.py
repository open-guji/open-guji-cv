# -*- coding: utf-8 -*-
"""按对定给字门槛（用户 12-29 12:00、12:08 PST 定：异义从严、异形放宽；每个字对、每个模型按标注各定门槛）。

`pair_clf.build` 出的模型，各对的 `p_min` 统一不低于 0.98、门槛之上不许有错。这里给建模型的脚本另一套定法，
只改模型文件里各对的 `p_min`、`tier` 和留出记录，**判字的代码（`pair_clf.judge`）不变**，所以不让各书产物过期；
新门槛要等组共用模型按它重建、发布后才生效。

- 异义（字对关系表里不是同一个字）：门槛＝折外最有把握的那个错再加 `MARGIN_DIFF`（对数几率），且概率不低于 `FLOOR_DIFF`。
  没把握的格交给后面的文意判字。录错代价大，宁可少给。
- 异形（同一个字的不同写法）：按把握从高到低排，取折外错率不超过 `RATE_SAME` 的最长前缀，门槛＝前缀末格的把握再加
  `MARGIN_SAME`。录错只是错了异体，代价小，不要求零错。
- 每形刻例少于 `MIN_PER_FORM_TH` 的对不给字。
- 诚实评估另做一层：外层按册留出，门槛只在外层的训练部分定，到外层留出上数错。异形对外层错率超过 `STOP_SAME`
  的停用（不给字，只留证据），外层一格也给不出的也不给；异义对外层有错的不升终判。
- 终判（档 3）：外层给字至少 `pair_clf.FINAL_MIN_GIVE` 格，且异义零错、异形错率不超过 `RATE_SAME`。

量法与五部史书上的数在 ai-team `domain/CV/形近字/算法对比-1229/按对定门槛/`：按册留出 异义放 29.6%→33.2%、错 3→0；
异形放 14.6%→45.5%，错率约 1%。
"""
from __future__ import annotations

import math

import numpy as np

from . import pair_clf as PC

MARGIN_DIFF = 2.5          # 异义：门槛比折外把握最高的错再高这么多（对数几率）
FLOOR_DIFF = 0.9           # 异义：门槛概率不低于此
RATE_SAME = 0.015          # 异形：折外前缀错率上限
MARGIN_SAME = 0.5          # 异形：前缀末格再加这么多
STOP_SAME = 0.03           # 异形：外层留出给字错率超过此就停用
MIN_PER_FORM_TH = 8        # 每形刻例少于此数不给字
NO_GIVE = 0.999999         # 不给字时写的 p_min（judge 实际给不出字）


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def pick_threshold(p: np.ndarray, y: np.ndarray, kind: str) -> float:
    """折外概率 → 门槛（对数几率）。`kind` 为 "diff"（异义）或 "same"（异形）。给不出时返回 inf。"""
    m = ~np.isnan(p)
    p, y = p[m], y[m]
    if len(p) < 4:
        return math.inf
    conf = np.clip(np.maximum(p, 1 - p), 1e-9, 1 - 1e-9)
    lg = np.log(conf / (1 - conf))
    err = (p >= 0.5) != y
    if kind == "diff":
        return max(_logit(FLOOR_DIFF), (float(lg[err].max()) if err.any() else 0.0) + MARGIN_DIFF)
    o = np.argsort(-lg)
    ce = np.cumsum(err[o])
    n = np.arange(1, len(lg) + 1)
    ok = np.nonzero(ce <= RATE_SAME * n)[0]
    if not len(ok):
        return math.inf
    return float(lg[o][ok.max()]) + MARGIN_SAME


def _oof(X: np.ndarray, y: np.ndarray, fold: np.ndarray) -> np.ndarray:
    """按折留出的概率；某折训练部分有一形不到 2 例时那折留空（nan）。"""
    out = np.full(len(y), np.nan)
    for f in np.unique(fold):
        tr = fold != f
        if min(int(y[tr].sum()), int((~y[tr]).sum())) < 2:
            continue
        w, b = PC._fit_lr(X[tr], y[tr])
        out[~tr] = PC._prob(w, b, X[~tr])
    return out


def _nested(X: np.ndarray, y: np.ndarray, fold: np.ndarray, kind: str) -> dict:
    """外层按折留出；门槛只用外层训练部分的内层折外分数定。返回 {n, give, give_err}。"""
    n = g = ge = 0
    folds = np.unique(fold)
    for f in folds:
        tr = np.nonzero(fold != f)[0]
        te = np.nonzero(fold == f)[0]
        n += len(te)
        if min(int(y[tr].sum()), int((~y[tr]).sum())) < MIN_PER_FORM_TH:
            continue
        inner = fold[tr]
        if len(np.unique(inner)) < 2:
            continue
        t = pick_threshold(_oof(X[tr], y[tr], inner), y[tr], kind)
        if not math.isfinite(t):
            continue
        w, b = PC._fit_lr(X[tr], y[tr])
        p = np.clip(PC._prob(w, b, X[te]), 1e-9, 1 - 1e-9)
        lg = np.abs(np.log(p / (1 - p)))
        give = lg >= t
        g += int(give.sum())
        ge += int((give & ((p >= 0.5) != y[te])).sum())
    return {"n": n, "give": g, "give_err": ge}


def rethreshold_pair(rec: dict, X: np.ndarray, y: np.ndarray, fold: np.ndarray, kind: str) -> dict:
    """一对字按新定法改 `p_min`、`tier`，加 `th` 记录。只动档 2、3 的对（档 0、1、context 原样返回）。"""
    if rec.get("tier") not in (2, 3) or kind not in ("diff", "same"):
        return rec
    rec = dict(rec)
    na, nb = int((~y).sum()), int(y.sum())
    th: dict = {"kind": kind}
    if min(na, nb) < MIN_PER_FORM_TH or len(np.unique(fold)) < 3:
        th["why"] = "每形刻例不够或册太少"
        rec.update(p_min=NO_GIVE, tier=2, th=th)
        return rec
    t = pick_threshold(_oof(X, y, fold), y, kind)
    nest = _nested(X, y, fold, kind)
    th["nested"] = nest
    rate = nest["give_err"] / nest["give"] if nest["give"] else 0.0
    if not math.isfinite(t) or not nest["give"] or (kind == "same" and rate > STOP_SAME):
        th["why"] = ("挑不出合格门槛" if not math.isfinite(t) else "外层留出一格也给不出" if not nest["give"]
                     else "留出错率超过停用线")
        rec.update(p_min=NO_GIVE, tier=2, th=th)
        return rec
    rec["p_min"] = min(round(1.0 / (1.0 + math.exp(-t)), 6), NO_GIVE)
    final = nest["give"] >= PC.FINAL_MIN_GIVE and (nest["give_err"] == 0 if kind == "diff" else rate <= RATE_SAME)
    rec["tier"] = 3 if final else 2
    rec["th"] = th
    return rec


def rethreshold(model: dict, exemplars: dict, emb: dict, fold_of, kind_of) -> dict:
    """整份模型按新定法重定门槛。`exemplars`、`emb`、`fold_of` 同 `pair_clf.build`；`kind_of(甲, 乙)` → "diff"／"same"／None
    （None＝不改这一对）。返回新模型，顶层加 `thresholds: "per_pair/1"`。"""
    out = dict(model)
    pairs = {}
    for k, rec in model["pairs"].items():
        a, b = rec.get("a"), rec.get("b")
        kind = kind_of(a, b) if a and b else None
        src = exemplars.get(a + b) or exemplars.get(b + a) or {}
        ids = [i for i, ch in src.items() if i in emb and ch in (a, b)]
        if kind is None or not ids:
            pairs[k] = rec
            continue
        X = np.stack([np.asarray(emb[i], dtype=np.float64) for i in ids])
        y = np.array([src[i] == b for i in ids])
        fold = np.array([fold_of(i) for i in ids])
        pairs[k] = rethreshold_pair(rec, X, y, fold, kind)
    out["pairs"] = pairs
    out["thresholds"] = "per_pair/1"
    return out


def kind_from_registry(path: str | None = None):
    """从形近字组登记表（`config/near_groups/v2.json`）取字对种类：`dict.class == "same"` 算异形，登记了别的类算异义，
    没登记返回 None（不改）。"""
    import json
    from pathlib import Path
    p = Path(path) if path else Path(__file__).resolve().parents[2] / "config" / "near_groups" / "v2.json"
    reg = json.loads(p.read_text(encoding="utf-8"))
    kinds: dict = {}
    for g in reg.get("groups", {}).values():
        for pk, r in (g.get("pairs") or {}).items():
            if len(pk) != 2:
                continue
            cls = (r.get("dict") or {}).get("class")
            k = "same" if cls == "same" else "diff"
            key = PC.pair_key(pk[0], pk[1])
            if kinds.get(key) != "diff":          # 同一对在几处登记，有一处算异义就从严
                kinds[key] = k
    return lambda a, b: kinds.get(PC.pair_key(a, b))
