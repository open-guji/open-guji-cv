# -*- coding: utf-8 -*-
"""异体字对分类器「按字对×书」放行名单（CV4，2026-12-24；CV0 定分工，GM3 口径：专用分类器按字形判，不是大模型凭文意）。

**唯一真源是 CV3 的过关清单** `config/groups/pair_clf_passlist.tsv`（CV3 脚本生成，不手抄；cv 与 manager 都读它；12-24 14:42 PST 三方定 TSV）。
本模块不另有名单格式、不另写一份。九列（制表符分隔，首行表头）：

    clf  pair  book(工作区 id)  n_exam  n_wrong  upper  exam_path  exam_sha256  basis

放行条件（缺一不放；**不信文件里的任何「过关」说法，自己按行重算**）：整份只能有一个 `clf`（行间不同＝拒跑）；行 n_exam≥30 且 n_wrong==0，
九列齐全、exam_sha256 共 64 位；合格行合计 N≥299（零错时单侧 95% 上界 ≤1%）才放；字对不分先后；书没列的一律不放。
`clf` 与现用 `pair_clf.json` 指纹不符＝拒跑（权重换了旧清单作废）；开着参数却没有清单文件＝拒跑；参数没开的书不受影响。
清单里出现 `ALLOWED_PAIRS_RAW` 七对以外的字对＝拒收报出（用户只说过这七对可用分类器放行）。
放行档固定最高档（tier 3，只认 5a.3 证据里 tier≥3 且带 `char` 的格），不再按对按书配档。

作用（`SeedAdmitParams.pair_clf_admit` 开着时，`seed_admit_lanes._pair_clf_admit_pass`）：**只放待审格**（含整理本缺字的格），
放分类器给的字；已放行格、人裁／种子、夹注 a/b 半格、专名、遮挡／排除格都不碰。放行记录：通道 `pair_clf`，
`evidence.pair_clf_admit = {clf, pair, tier, p, char}`（字段名别改，manager 按它自动停放），按 `clf` 或 `pair` 能整批撤回。
冲突不放（留待审，`evidence.pair_clf_admit_conflict`）：整理本字／坐标对位字是这一对以外的第三个字，或库首位是这对里的另一个字。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

TIER = 3
MIN_COMBINED_N = 299       # 合并零错的最小格数：单侧 95% Clopper-Pearson 上界 1−0.05^(1/299)≈0.998% ≤ 1%
ALLOWED_PAIRS_RAW = ("髙高", "吕呂", "从從", "黃黄", "彙彚", "卽即", "増增")   # 用户说过可用分类器放行的对（协调者 12-24 定；徳德、逺遠先不接）；其他对只备考题、不登记不放
COLUMNS = ("clf", "pair", "book", "n_exam", "n_wrong", "upper", "exam_path", "exam_sha256", "basis")


def pair_key(a: str, b: str) -> str:
    return "".join(sorted((a, b)))


ALLOWED_PAIRS = frozenset(pair_key(p[0], p[1]) for p in ALLOWED_PAIRS_RAW)


def load(path: str | Path) -> dict:
    """读 CV3 过关清单 TSV → {"clf": 权重指纹, "combined_ok": bool, "combined_n": int, "pairs": {pair_key: {书 id: {"tier": 3, "min_p": None}}}}。
    合并 N<299 ＝ pairs 空（一格不放）；表头不对、整份指纹不唯一直接抛 ValueError，不静默当没写。"""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines or tuple(lines[0].split("\t")) != COLUMNS:
        raise ValueError(f"pair_clf_admit 清单表头要是 {' '.join(COLUMNS)}（CV3 过关清单格式）（{path}）")
    rows = [dict(zip(COLUMNS, ln.split("\t"))) for ln in lines[1:]]
    clfs = {r["clf"] for r in rows if r.get("clf")}
    if len(clfs) > 1:
        raise ValueError(f"pair_clf_admit 清单里权重指纹不唯一 {sorted(clfs)}：整份只能一个指纹（{path}）")
    clf = next(iter(clfs), "")
    bad = sorted({r["pair"] for r in rows if r.get("pair") and not (len(r["pair"]) == 2 and pair_key(r["pair"][0], r["pair"][1]) in ALLOWED_PAIRS)})
    if bad:
        raise ValueError(f"pair_clf_admit 清单里有不在可放行范围内的字对 {bad}（只许 {' '.join(ALLOWED_PAIRS_RAW)}；徳德、逺遠先不接，其他对待协调者问用户）（{path}）")
    good: list[tuple[str, str, int]] = []
    for r in rows:
        if any(not (r.get(k) or "").strip() for k in COLUMNS):
            continue
        cs = list(r["pair"])
        try:
            n, k = int(r["n_exam"]), int(r["n_wrong"])
        except ValueError:
            continue
        if len(cs) != 2 or cs[0] == cs[1] or n < 30 or k != 0 or len(r["exam_sha256"]) != 64:
            continue
        good.append((pair_key(*cs), r["book"], n))
    total = sum(n for _, _, n in good)
    ok = bool(clf) and total >= MIN_COMBINED_N
    pairs: dict[str, dict] = {}
    for pk, book, _ in good if ok else []:
        pairs.setdefault(pk, {})[book] = {"tier": TIER, "min_p": None}
    return {"clf": clf, "combined_ok": ok, "combined_n": total, "pairs": pairs}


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


def load_from_model(clf_path: str | Path) -> dict:
    """从 `pair_clf.json` 内嵌的按册外层留出契约（`th.nested`）生成放行表（无硬编码 7 对白名单）。

    返回与 `load()` 兼容的结构外加 `contracts` 映射，按 `kind`（`diff` 零错 / `same` ≤1.5% 异形策略 / 禁 `context`）分轨。
    """
    from . import pair_clf_contract as _pcc

    contracts = _pcc.load_contract(clf_path)
    clf = next((c.clf for c in contracts.values() if c.clf), "")
    pairs: dict[str, dict] = {}
    total = 0
    for pk, c in contracts.items():
        if not c.eligible_standalone:
            continue
        total += c.nested_give
        pairs[pk] = {
            "*": {
                "tier": int(c.tier) if isinstance(c.tier, int) else TIER,
                "min_p": c.p_min,
                "kind": c.kind,
                "contract": c.reason,
            }
        }
    return {
        "clf": clf,
        "combined_ok": bool(clf and pairs),
        "combined_n": total,
        "pairs": pairs,
        "contracts": contracts,
    }
