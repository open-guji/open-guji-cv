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

**门槛参数可逐层配置**（用户 12-29 12:33 PST：沿用现行算法，门槛要能灵活控制）：建模时给一份门槛设置（`build_pair_clf
--th-config`），按 缺省 → 种类（`kinds.diff`／`kinds.same`）→ 字组（`groups.<登记表组号>`）→ 字对（`pairs.<两字>`）逐层覆盖，
后面的盖前面的。可配的键见 `PARAM_KEYS`；字对层另收 `p_min`（钉死门槛，不按留出算）和 `off`（停用，不给字）。
每对用到的参数写进模型里该对的 `th.params`，查得到当时怎么定的。运行时还可以在 `glyph_match.stages.pair.p_min` 再盖一层
（见 `steps/glyph_stages.py`），那一层只动给字门槛、不升终判。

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

#: 门槛设置里可配的键 → 缺省值（就是上面几个常数）
PARAM_KEYS = ("margin_diff", "floor_diff", "rate_same", "margin_same", "stop_same", "min_per_form")
LAYER_KEYS = ("default", "kinds", "groups", "pairs")


def defaults() -> dict:
    return {"margin_diff": MARGIN_DIFF, "floor_diff": FLOOR_DIFF, "rate_same": RATE_SAME, "margin_same": MARGIN_SAME,
            "stop_same": STOP_SAME, "min_per_form": MIN_PER_FORM_TH}


def check_config(cfg: dict | None) -> dict:
    """门槛设置校验：只收已知的层和键，数值要在合理范围内。返回原样（None→{}）。"""
    cfg = dict(cfg or {})
    bad = set(cfg) - set(LAYER_KEYS) - {"$comment", "v"}
    if bad:
        raise ValueError(f"门槛设置不认识的层：{sorted(bad)}（只收 {LAYER_KEYS}）")

    def one(where: str, d: dict, pair: bool) -> None:
        if not isinstance(d, dict):
            raise ValueError(f"门槛设置 {where} 要是对象")
        ok = set(PARAM_KEYS) | ({"p_min", "off"} if pair else set()) | {"$comment"}
        if set(d) - ok:
            raise ValueError(f"门槛设置 {where} 不认识的键：{sorted(set(d) - ok)}")
        for k in ("floor_diff", "rate_same", "stop_same", "p_min"):
            if k in d and not (0.0 <= float(d[k]) < 1.0):
                raise ValueError(f"门槛设置 {where}.{k} 要在 [0, 1) 之间：{d[k]}")
        if "p_min" in d and float(d["p_min"]) < 0.5:
            raise ValueError(f"门槛设置 {where}.p_min 不能低于 0.5：{d['p_min']}")
        if "min_per_form" in d and int(d["min_per_form"]) < 2:
            raise ValueError(f"门槛设置 {where}.min_per_form 至少 2：{d['min_per_form']}")

    one("default", cfg.get("default") or {}, False)
    for k, d in (cfg.get("kinds") or {}).items():
        if k not in ("diff", "same"):
            raise ValueError(f"门槛设置 kinds 只收 diff、same：{k}")
        one(f"kinds.{k}", d, False)
    for k, d in (cfg.get("groups") or {}).items():
        one(f"groups.{k}", d, False)
    for k, d in (cfg.get("pairs") or {}).items():
        if len(k) != 2:
            raise ValueError(f"门槛设置 pairs 的键要是两个字：{k}")
        one(f"pairs.{k}", d, True)
    return cfg


def params_for(cfg: dict | None, a: str, b: str, kind: str, groups=()) -> dict:
    """一对字最终用的参数：缺省 → kinds → groups（`groups` 为该对所在的登记表组号，几组都盖，按给的次序）→ pairs。"""
    cfg = cfg or {}
    out = defaults()
    layers = [cfg.get("default") or {}, (cfg.get("kinds") or {}).get(kind) or {}]
    layers += [(cfg.get("groups") or {}).get(g) or {} for g in groups]
    pk = PC.pair_key(a, b)
    layers += [d for k, d in (cfg.get("pairs") or {}).items() if PC.pair_key(k[0], k[1]) == pk]
    for d in layers:
        out.update({k: v for k, v in d.items() if k != "$comment"})
    return out


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def pick_threshold(p: np.ndarray, y: np.ndarray, kind: str, prm: dict | None = None) -> float:
    """折外概率 → 门槛（对数几率）。`kind` 为 "diff"（异义）或 "same"（异形）。给不出时返回 inf。`prm` 缺省＝`defaults()`。"""
    prm = prm or defaults()
    m = ~np.isnan(p)
    p, y = p[m], y[m]
    if len(p) < 4:
        return math.inf
    conf = np.clip(np.maximum(p, 1 - p), 1e-9, 1 - 1e-9)
    lg = np.log(conf / (1 - conf))
    err = (p >= 0.5) != y
    if kind == "diff":
        return max(_logit(float(prm["floor_diff"])), (float(lg[err].max()) if err.any() else 0.0) + float(prm["margin_diff"]))
    o = np.argsort(-lg)
    ce = np.cumsum(err[o])
    n = np.arange(1, len(lg) + 1)
    ok = np.nonzero(ce <= float(prm["rate_same"]) * n)[0]
    if not len(ok):
        return math.inf
    return float(lg[o][ok.max()]) + float(prm["margin_same"])


def _scale_concat(X: np.ndarray, tr_mask: np.ndarray, va_mask: np.ndarray | None,
                  extra_X: np.ndarray | None, extra_scale: float):
    if extra_X is None:
        return X[tr_mask], (X[va_mask] if va_mask is not None else None)
    mu = extra_X[tr_mask].mean(0)
    sd = extra_X[tr_mask].std(0) + 1e-6
    Xtr = np.hstack([X[tr_mask], ((extra_X[tr_mask] - mu) / sd) * extra_scale])
    Xva = np.hstack([X[va_mask], ((extra_X[va_mask] - mu) / sd) * extra_scale]) if va_mask is not None else None
    return Xtr, Xva


def _oof(X: np.ndarray, y: np.ndarray, fold: np.ndarray,
         extra_X: np.ndarray | None = None, extra_scale: float = PC.EXTRA_SCALE) -> np.ndarray:
    """按折留出的概率；某折训练部分有一形不到 2 例时那折留空（nan）。"""
    out = np.full(len(y), np.nan)
    for f in np.unique(fold):
        tr = fold != f
        if min(int(y[tr].sum()), int((~y[tr]).sum())) < 2:
            continue
        Xtr, Xva = _scale_concat(X, tr, ~tr, extra_X, extra_scale)
        w, b = PC._fit_lr(Xtr, y[tr])
        out[~tr] = PC._prob(w, b, Xva)
    return out


def _nested(X: np.ndarray, y: np.ndarray, fold: np.ndarray, kind: str, prm: dict | None = None,
            extra_X: np.ndarray | None = None, extra_scale: float = PC.EXTRA_SCALE) -> dict:
    """外层按折留出；门槛只用外层训练部分的内层折外分数定。返回 {n, give, give_err}。"""
    prm = prm or defaults()
    n = g = ge = 0
    folds = np.unique(fold)
    for f in folds:
        tr = np.nonzero(fold != f)[0]
        te = np.nonzero(fold == f)[0]
        n += len(te)
        if min(int(y[tr].sum()), int((~y[tr]).sum())) < int(prm["min_per_form"]):
            continue
        inner = fold[tr]
        if len(np.unique(inner)) < 2:
            continue
        ex_tr = extra_X[tr] if extra_X is not None else None
        t = pick_threshold(_oof(X[tr], y[tr], inner, extra_X=ex_tr, extra_scale=extra_scale), y[tr], kind, prm)
        if not math.isfinite(t):
            continue
        Xtr, Xte = _scale_concat(X, tr, te, extra_X, extra_scale)
        w, b = PC._fit_lr(Xtr, y[tr])
        p = np.clip(PC._prob(w, b, Xte), 1e-9, 1 - 1e-9)
        lg = np.abs(np.log(p / (1 - p)))
        give = lg >= t
        g += int(give.sum())
        ge += int((give & ((p >= 0.5) != y[te])).sum())
    return {"n": n, "give": g, "give_err": ge}


def rethreshold_pair(rec: dict, X: np.ndarray, y: np.ndarray, fold: np.ndarray, kind: str,
                     prm: dict | None = None, extra_X: np.ndarray | None = None,
                     extra_scale: float = PC.EXTRA_SCALE) -> dict:
    """一对字按新定法改 `p_min`、`tier`，加 `th` 记录。只动档 2、3 的对（档 0、1、context 原样返回）。
    `prm`＝`params_for` 给的参数（缺省＝`defaults()`；给了就记进 `th.params`）。`prm.off` 真＝停用；`prm.p_min`＝钉死门槛
    （档仍按留出定：钉的门槛没有留出证据，留出不合格的对钉了也只到档 2）。"""
    if rec.get("tier") not in (2, 3) or kind not in ("diff", "same"):
        return rec
    given = prm is not None
    prm = {**defaults(), **(prm or {})}
    rec = dict(rec)
    na, nb = int((~y).sum()), int(y.sum())
    th: dict = {"kind": kind}
    if given:
        th["params"] = {k: prm[k] for k in sorted(prm)}
    if prm.get("off"):
        th["why"] = "门槛设置里停用"
        rec.update(p_min=NO_GIVE, tier=2, th=th)
        return rec
    if min(na, nb) < int(prm["min_per_form"]) or len(np.unique(fold)) < 3:
        th["why"] = "每形刻例不够或册太少"
        rec.update(p_min=NO_GIVE, tier=2, th=th)
        return rec
    t = pick_threshold(_oof(X, y, fold, extra_X=extra_X, extra_scale=extra_scale), y, kind, prm)
    nest = _nested(X, y, fold, kind, prm, extra_X=extra_X, extra_scale=extra_scale)
    th["nested"] = nest
    rate = nest["give_err"] / nest["give"] if nest["give"] else 0.0
    ok = math.isfinite(t) and nest["give"] and not (kind == "same" and rate > float(prm["stop_same"]))
    final = bool(ok) and nest["give"] >= PC.FINAL_MIN_GIVE and (
        nest["give_err"] == 0 if kind == "diff" else rate <= float(prm["rate_same"]))
    unpinned_p_min = (
        min(round(1.0 / (1.0 + math.exp(-t)), 6), NO_GIVE)
        if math.isfinite(t) else NO_GIVE
    )
    if prm.get("p_min") is not None:
        pinned_p = min(float(prm["p_min"]), NO_GIVE)
        th["pinned"] = True
        rec["p_min"] = pinned_p
        # 钉死门槛只有在「不比留出验证过的门槛更松」时才能沿用终判档；放宽门槛须重做留出验收。
        rec["tier"] = 3 if (final and pinned_p >= unpinned_p_min) else 2
        rec["th"] = th
        return rec
    if not ok:
        th["why"] = ("挑不出合格门槛" if not math.isfinite(t) else "外层留出一格也给不出" if not nest["give"]
                     else "留出错率超过停用线")
        rec.update(p_min=NO_GIVE, tier=2, th=th)
        return rec
    rec["p_min"] = unpinned_p_min
    rec["tier"] = 3 if final else 2
    rec["th"] = th
    return rec


def rethreshold(model: dict, exemplars: dict, emb: dict, fold_of, kind_of, cfg: dict | None = None,
                group_of=None, extra_emb: dict | None = None) -> dict:
    """整份模型按新定法重定门槛。`exemplars`、`emb`、`fold_of` 同 `pair_clf.build`；`kind_of(甲, 乙)` → "diff"／"same"／None
    （None＝不改这一对）。`cfg`＝门槛设置（见模块说明，None＝全用缺省、模型逐字与加这一层之前相同）；
    `group_of(甲, 乙)` → 该对所在登记表组号的序列（给字组层用）。
    `extra_emb`：{样本 id: 附加特征向量}，用于带 `extra="bar6"` 的对；未提供时保留原条目不重算，避免丢特征。
    返回新模型，顶层加 `thresholds: "per_pair/1"`。"""
    if cfg is not None:
        check_config(cfg)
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
        extra_X = None
        extra_scale = float(rec.get("extra_scale", PC.EXTRA_SCALE))
        if rec.get("extra") == PC.EXTRA_BAR6:
            if not extra_emb or not all(i in extra_emb for i in ids):
                pairs[k] = rec
                continue
            extra_X = np.stack([np.asarray(extra_emb[i], dtype=np.float64) for i in ids])
        X = np.stack([np.asarray(emb[i], dtype=np.float64) for i in ids])
        y = np.array([src[i] == b for i in ids])
        fold = np.array([fold_of(i) for i in ids])
        prm = None if cfg is None else params_for(cfg, a, b, kind, tuple(group_of(a, b)) if group_of else ())
        pairs[k] = rethreshold_pair(rec, X, y, fold, kind, prm, extra_X=extra_X, extra_scale=extra_scale)
    out["pairs"] = pairs
    out["thresholds"] = "per_pair/1"
    if cfg is not None:
        import hashlib
        import json
        out["th_config_sha"] = hashlib.sha256(json.dumps(cfg, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]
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


def groups_from_registry(path: str | None = None):
    """从登记表取 字对 → 所在组号（几组都列，按组号排）。给 `rethreshold(group_of=...)` 用。"""
    import json
    from pathlib import Path
    p = Path(path) if path else Path(__file__).resolve().parents[2] / "config" / "near_groups" / "v2.json"
    reg = json.loads(p.read_text(encoding="utf-8"))
    out: dict = {}
    for gid in sorted(reg.get("groups", {})):
        for pk in (reg["groups"][gid].get("pairs") or {}):
            if len(pk) == 2:
                out.setdefault(PC.pair_key(pk[0], pk[1]), []).append(gid)
    return lambda a, b: out.get(PC.pair_key(a, b), [])
