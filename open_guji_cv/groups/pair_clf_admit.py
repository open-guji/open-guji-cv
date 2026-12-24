# -*- coding: utf-8 -*-
"""异体字对分类器「按字对×书」放行名单（CV4，2026-12-24；CV0 定分工，GM3 口径：专用分类器按字形判，不是大模型凭文意）。

书级文件（数据目录 `config/groups/pair_clf_admit.yaml`，随中心库走；**缺省没有＝全关**）：

    schema: pair_clf_admit/1
    clf: <pair_clf.json 的指纹，16 位>        # 名单只认这一版权重；权重换了，名单作废、各对重新过关
    pairs:
      髙高:
        books:                                # 书 id（＝工作区 id）；**没列的书一律不放**（CV3 12-24 定的写法）
          988g3f0wsu: {tier: 3}               # 只认该对在 5a.3 证据里 tier ≥ 3 且带 `char`（p ≥ p_min）的格
          98y6h42f41: {tier: 3, min_p: 0.97}  # min_p 可再收紧（缺省不加）

作用（`SeedAdmitParams.pair_clf_admit` 开着时，`seed_admit_lanes._pair_clf_admit_pass`）：**只放待审格**（含整理本缺字的格），
放分类器给的字；已放行格、人裁／种子、夹注 a/b 半格、专名、遮挡／排除格都不碰。放行记录：通道 `pair_clf`、
`evidence.pair_clf_admit = {clf, pair, tier, p, p_min, char}`，按 `clf`（权重版本）或 `pair` 能整批撤回。
书文（整理本）字或库首位若是该对的另一个字＝冲突，留待审（`evidence.pair_clf_admit_conflict`），不放。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

SCHEMA = "pair_clf_admit/1"


def pair_key(a: str, b: str) -> str:
    return "".join(sorted((a, b)))


def load(path: str | Path) -> dict:
    """→ {"clf": 权重指纹, "pairs": {pair_key: {书 id: {"tier": int, "min_p": float|None}}}}；写错直接抛 ValueError，不静默当没写。"""
    import yaml
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if doc.get("schema") != SCHEMA:
        raise ValueError(f"pair_clf_admit 要 schema: {SCHEMA}（{path}）")
    clf = str(doc.get("clf") or "")
    if not clf:
        raise ValueError(f"pair_clf_admit 要写 clf（pair_clf.json 的指纹，名单只认这一版权重）（{path}）")
    pairs: dict[str, dict] = {}
    for k, v in (doc.get("pairs") or {}).items():
        cs = list(str(k))
        if len(cs) != 2 or cs[0] == cs[1] or not isinstance(v, dict) or not isinstance(v.get("books"), dict):
            raise ValueError(f"pair_clf_admit 对 {k!r} 写得不对：要两个不同的字、下面写 books: {{书id: {{tier: N}}}}（{path}）")
        books: dict[str, dict] = {}
        for b, e in v["books"].items():
            e = e or {}
            if not isinstance(e, dict) or int(e.get("tier", 0)) < 2:
                raise ValueError(f"pair_clf_admit 对 {k!r} 书 {b!r}：要 tier≥2（{path}）")
            mp = e.get("min_p")
            books[str(b)] = {"tier": int(e["tier"]), "min_p": float(mp) if mp is not None else None}
        pairs[pair_key(*cs)] = books
    return {"clf": clf, "pairs": pairs}


def fingerprint(path: str | Path | None, clf_path: str | Path | None) -> str:
    """名单文件内容＋当前分类器权重的指纹。权重换了指纹就变，产物判过期；名单里写的 clf 与实际权重对不上由 `check` 拒跑。"""
    from . import pair_clf
    h = hashlib.sha256()
    h.update(Path(path).read_bytes() if path and Path(path).exists() else b"missing")
    h.update(pair_clf.fingerprint(clf_path).encode())
    return h.hexdigest()[:16]


def check(table: dict, clf_path: str | Path | None) -> None:
    """名单记的权重指纹必须等于现用 `pair_clf.json` 的指纹，否则拒跑（换了权重不许沿用旧名单放行）。"""
    from . import pair_clf
    now = pair_clf.fingerprint(clf_path)
    if table["clf"] != now:
        raise ValueError(f"pair_clf_admit 名单记的权重指纹是 {table['clf']}，现用 pair_clf.json 是 {now}：权重换了，各对要重新过关、重写名单")
