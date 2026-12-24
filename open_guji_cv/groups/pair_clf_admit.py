# -*- coding: utf-8 -*-
"""异体字对分类器「按字对×书」放行名单（CV4，2026-12-24；CV0 定分工，GM3 口径：专用分类器按字形判，不是大模型凭文意）。

**唯一真源是 CV3 的过关清单** `config/groups/pair_clf_pass.json`（脚本 ai-team `domain/CV/CV3/异体分类器过关清单-1224/gen_pair_clf_pass.py` 生成，
不手抄；cv 与 manager 都读它，manager 的 `pair_clf_accepted.json` 是其 `passed` 行的子集）。本模块不另有名单格式、不另写一份。

    {"clf": <pair_clf.json 的指纹16位>, "combined_ok": true,
     "rows": [{"clf","pair","book"(工作区 id),"n_exam","n_err","upper95","exam_list","exam_sha256","basis","passed"}]}

放行条件（缺一不放）：整份 `combined_ok`（passed 行合并上界 ≤1%）；行 `passed` 且 n_exam≥30、n_err==0；行的 `clf` 等于整份的 `clf`；
必填项（clf、pair、book、n_exam、n_err、upper95、exam_list、exam_sha256 共 64 位、basis）齐全，缺项的行直接丢弃；书没列的一律不放；
整份 `clf` 与现用 `pair_clf.json` 指纹不符＝拒跑（权重换了旧清单作废）。没有清单文件＝全关。
放行档固定最高档（tier 3，只认 5a.3 证据里 tier≥3 且带 `char` 的格），不再按对按书配档。

作用（`SeedAdmitParams.pair_clf_admit` 开着时，`seed_admit_lanes._pair_clf_admit_pass`）：**只放待审格**（含整理本缺字的格），
放分类器给的字；已放行格、人裁／种子、夹注 a/b 半格、专名、遮挡／排除格都不碰。放行记录：通道 `pair_clf`，
`evidence.pair_clf_admit = {clf, pair, tier, p, char}`，按 `clf`（权重版本）或 `pair` 能整批撤回。
冲突不放（留待审，`evidence.pair_clf_admit_conflict`）：整理本字／坐标对位字是这一对以外的第三个字，或库首位是这对里的另一个字。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

TIER = 3
REQUIRED = ("clf", "pair", "book", "n_exam", "n_err", "upper95", "exam_list", "exam_sha256", "basis")


def pair_key(a: str, b: str) -> str:
    return "".join(sorted((a, b)))


def load(path: str | Path) -> dict:
    """读 CV3 过关清单 → {"clf": 权重指纹, "combined_ok": bool, "pairs": {pair_key: {书 id: {"tier": 3, "min_p": None}}}}。
    整份不是 combined_ok ＝ pairs 空（一格不放）；清单写错（不是 json、没 clf／rows）直接抛 ValueError，不静默当没写。"""
    import json
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"pair_clf_admit 清单不是合法 json（{path}）：{e}")
    clf = str((doc or {}).get("clf") or "") if isinstance(doc, dict) else ""
    if not clf or not isinstance(doc.get("rows"), list):
        raise ValueError(f"pair_clf_admit 清单要有 clf 与 rows（CV3 过关清单格式）（{path}）")
    ok = bool(doc.get("combined_ok"))
    pairs: dict[str, dict] = {}
    for r in doc["rows"] if ok else []:
        if not isinstance(r, dict) or any(r.get(k) in (None, "") for k in REQUIRED):
            continue
        cs = list(str(r["pair"]))
        if (r.get("passed") is not True or str(r["clf"]) != clf or len(cs) != 2 or cs[0] == cs[1]
                or int(r["n_exam"]) < 30 or int(r["n_err"]) != 0 or len(str(r["exam_sha256"])) != 64):
            continue
        pairs.setdefault(pair_key(*cs), {})[str(r["book"])] = {"tier": TIER, "min_p": None}
    return {"clf": clf, "combined_ok": ok, "pairs": pairs}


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
