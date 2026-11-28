"""形近字组 benchmark 打分（CV4，2026-11-28）：收尾产物 × dataset `char-groups/labels/unified.jsonl` 人裁 → 每组、每书的组内首选对率、弃权率、放错字。

纯计算，不碰产物目录以外的东西；`eval/benches/decide_groups.py` 负责跑出产物并调它。不新增金标（Sheldon 11-28 暂停标注），
现成人工数据就是 unified.jsonl（殿本 vol01–vol50，刻形 shape／文意 reading 两种标注）。

口径（组×格：一个字可属多组，各组各算；人裁格＝产物 channel 为 human 的不算，bench 本来就关人裁）：
- **取哪个人裁字**：`reading`（按文意）优先的组是 `READING_FIRST`（己已巳 jys、日曰 ry，Sheldon 11-28 定它们只做文意区分）；其余组 `shape`（刻形）优先，没有再用 reading。
  人裁字不在本组成员里的格不进这一组（人裁记在旧切分的格号上、重切后同号指向别的字，叫格号漂移，不算本组的格）。
- **机器首选** m＝产物 `char`（放行格就是放行字，送审格是收尾的首选字）。
- **结果**：放行且 m＝人裁字 → 放对｜放行且 m 与人裁字是异体（variants 图／edges.tsv）→ 放成异体｜放行其余 → 放错字｜
  送审且 m＝人裁字 → 拦住·首选对｜送审其余（含没有首选）→ 拦住·首选错。**不折叠** 己已巳、日曰（decide 的金标判对折叠，组 benchmark 就是要区分它们）。
- **放错字再分两档**：`wrong_admit`＝放行字 m 也在本组里却与人裁字不同（组内混淆，必须 0）；`wrong_admit_outside`＝m 不在本组（多半是格号漂移或字块切错，
  也可能是真错，单列、人看，不进护栏）。
- **指标**：n（有人裁、产物里有这格）、放行率、弃权率＝送审÷n、首选对率＝(放对＋放成异体＋拦住·首选对)÷n、首选精确率（不含放成异体）、absent（人裁格号在产物里找不到）。
- 没数据的组：注册表里有、但这本书一个人裁格都没有（`no_data`）；不足 30 格的（`small_n`，Sheldon 11-27 定每组 test 金标约 30–50 格）单列。
"""
from __future__ import annotations

import collections
import json
from pathlib import Path
from typing import Callable, Iterable

READING_FIRST = frozenset({"jys", "ry"})
SMALL_N = 30
OUTCOMES = ("放对", "放成异体", "放错字", "拦住·首选对", "拦住·首选错")


def load_labels(path: Path, vols: Iterable[str] | None = None) -> dict[str, dict[str, str]]:
    """unified.jsonl → {格 id: {"shape": 字, "reading": 字}}；只收 kind 为 shape／reading 且 form 有字的行。`vols` 给了就只收这些册（`book` 字段）。"""
    want = set(vols) if vols is not None else None
    out: dict[str, dict[str, str]] = collections.defaultdict(dict)
    p = Path(path)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("kind") not in ("shape", "reading") or not r.get("form"):
            continue
        if want is not None and r.get("book") not in want:
            continue
        out[r["id"]][r["kind"]] = r["form"]
    return out


def human_form(lab: dict[str, str], gid: str) -> str | None:
    order = ("reading", "shape") if gid in READING_FIRST else ("shape", "reading")
    return next((lab[k] for k in order if lab.get(k)), None)


def classify(m: str | None, admit: bool, f: str, members: frozenset, is_var: Callable[[str, str], bool]) -> tuple[str, bool]:
    """→（结果, 放错字时是否组外）。"""
    if admit:
        if m == f:
            return "放对", False
        if m and is_var(m, f):
            return "放成异体", False
        return "放错字", not (m in members)
    return ("拦住·首选对" if m and m == f else "拦住·首选错"), False


def score_groups(cells: Iterable[dict], labels: dict[str, dict[str, str]], groups: dict[str, dict],
                 is_var: Callable[[str, str], bool] = lambda a, b: False) -> dict:
    """`cells`：产物里的格 {id, char, admit, channel}；`groups`：{组 id: {name, kind, members}}。
    → {by_group: {gid: 计数＋比率}, rows: [逐格], absent: {gid: n}, no_data: [gid], small_n: [gid]}。"""
    seen = {c["id"]: c for c in cells}
    of: dict[str, list[str]] = collections.defaultdict(list)
    for gid, g in groups.items():
        for ch in g["members"]:
            of[ch].append(gid)
    per: dict[str, collections.Counter] = {gid: collections.Counter() for gid in groups}
    rows: list[dict] = []
    for cid, lab in sorted(labels.items()):
        gids = sorted({gid for f in lab.values() for gid in of.get(f, [])})
        c = seen.get(cid)
        for gid in gids:
            f = human_form(lab, gid)
            if f is None or f not in groups[gid]["members"]:
                continue
            if c is None:
                per[gid]["absent"] += 1
                continue
            if c.get("channel") == "human":
                continue
            m = c.get("char")
            oc, outside = classify(m, bool(c.get("admit")), f, frozenset(groups[gid]["members"]), is_var)
            per[gid]["n"] += 1
            per[gid][oc] += 1
            if oc == "放错字":
                per[gid]["wrong_admit_outside" if outside else "wrong_admit"] += 1
            rows.append({"id": f"{gid}|{cid}", "group": gid, "cell": cid, "truth": f, "algo": m, "admit": bool(c.get("admit")),
                         "channel": c.get("channel"), "outcome": oc, "outside": outside if oc == "放错字" else None,
                         "ok": oc in ("放对", "放成异体", "拦住·首选对")})
    by_group: dict[str, dict] = {}
    for gid, c in per.items():
        n = c["n"]
        rate = lambda a: round(a / n, 4) if n else None          # noqa: E731
        adm = c["放对"] + c["放成异体"] + c["放错字"]
        by_group[gid] = {"name": groups[gid].get("name"), "kind": groups[gid].get("kind"), "n": n, "absent": c["absent"],
                         **{k: c[k] for k in OUTCOMES}, "wrong_admit": c["wrong_admit"], "wrong_admit_outside": c["wrong_admit_outside"],
                         "admit_rate": rate(adm), "abstain_rate": rate(n - adm),
                         "top1_ok_rate": rate(c["放对"] + c["放成异体"] + c["拦住·首选对"]),
                         "top1_exact_rate": rate(c["放对"] + c["拦住·首选对"])}
    return {"by_group": by_group, "rows": rows,
            "no_data": sorted(g for g, v in by_group.items() if v["n"] == 0),
            "small_n": sorted(g for g, v in by_group.items() if 0 < v["n"] < SMALL_N)}


def totals(by_group: dict[str, dict]) -> dict:
    """组×格合计的整体指标（同一格属多组时重复计，所以叫组×格）。"""
    t = collections.Counter()
    for v in by_group.values():
        t.update({k: v[k] for k in ("n", "absent", "wrong_admit", "wrong_admit_outside", *OUTCOMES)})
    n = t["n"]
    rate = lambda a: round(a / n, 4) if n else None              # noqa: E731
    adm = t["放对"] + t["放成异体"] + t["放错字"]
    return {"group_cells": n, "groups_with_data": sum(1 for v in by_group.values() if v["n"]), "absent": t["absent"],
            "wrong_admit": t["wrong_admit"], "wrong_admit_outside": t["wrong_admit_outside"], "variant_admit": t["放成异体"],
            "admit_rate": rate(adm), "abstain_rate": rate(n - adm),
            "top1_ok_rate": rate(t["放对"] + t["放成异体"] + t["拦住·首选对"]),
            "top1_exact_rate": rate(t["放对"] + t["拦住·首选对"])}
