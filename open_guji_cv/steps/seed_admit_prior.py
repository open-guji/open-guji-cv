# -*- coding: utf-8 -*-
"""旧放行、同格、同字的不退审（`SeedAdmitParams.prior_admit`，缺省关；用户 12-29 18:19 PST 同意）。

重跑换了更严的放行规矩（engine 模式、形近字守卫）后，旧包里已放行、新包里**同一格**（框几乎重合；重切后格号会错位，所以不看格号）**同一个字**的格，
不该只因规矩变严就退回待审——字没变，只是证据没变化。这一遍在收尾（`_final_gate`）之后、排除名单之前：把这样的格放回去，
通道、provenance 沿用旧包的，`evidence.prior_admit` 记旧包标签、旧通道、旧疑点（可按它整批撤）。

输入 `<prior_admit 目录>/<册>.jsonl`，每行 `{"id","char","bbox":[x0,y0,x1,y1](页坐标),"ch":旧通道,"prov":旧 provenance}`，由 manager
从旧主包的 `char_decide`＋`char_index` 导出（只收 admit=true 且非人裁的格）。

只放回退审原因（引擎 `decision_trace.reason`）属形近字／异体对一族（`LIFT_TRACE`）的格（别的原因是各自的安全闸，不绕）。不放回：人裁／种子、有硬疑点（遮挡、排除、护栏、专名、空格／高格上下文）的格；新字≠旧字、框 IoU<`MIN_IOU` 的格
（切分变了就不是同一格）。同一个旧格只放回给 IoU 最高的那个新格。只升不降，不碰已放行格。"""
from __future__ import annotations

import functools
import json
import os
from pathlib import Path

MIN_IOU = 0.7
_HARD = ("occluded", "excluded", "context_blank_cell", "context_tall_cell")
#: 只放回「放行规矩变严」造成的退审：形近字／异体对一族。判据取收尾引擎的 `evidence.decision_trace.reason`（`pending_reason` 此时还没盖，
#: 在 `stamp_page` 里）。别的退审原因（整理本对不上、碎字、符号没参照、人裁没绑格…）是各自的安全闸，与这条规则无关，不在这里绕过。
LIFT_TRACE = frozenset({"hold:near_form_risk", "hold:variant_tie", "hold:guard_variant_tie", "hold:witness3_near_pair_hold",
                        "hold:ref_lib_variant"})
_GUARD_OK = ("护栏:variant_tie",)            # 异体对平局守卫就是这条规则变严的那一族；别的护栏（conflict、never_match 等）是真冲突，不放回


@functools.lru_cache(maxsize=8)
def _load(path: str, mtime: float) -> dict[int, dict[str, dict]]:
    """{页: {格号: 行}}。"""
    out: dict[int, dict[str, dict]] = {}
    for ln in Path(path).read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        r = json.loads(ln)
        try:
            pg = int(str(r["id"]).split(":")[1])
        except (KeyError, ValueError, IndexError):
            continue
        out.setdefault(pg, {})[r["id"]] = r
    return out


def prior_rows(root: str, vol: str) -> dict[int, dict[str, dict]]:
    f = Path(root) / f"{vol}.jsonl"
    if not f.is_file():
        return {}
    return _load(str(f), os.stat(f).st_mtime)


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def prior_admit_pass(res, rows: dict[str, dict], boxes: dict[str, list], tag: str = "") -> int:
    """`rows`：本页旧放行 {旧格号: 行}；`boxes`：本页新切分 {格号: bbox_page}。→ 放回的格数。"""
    if not rows:
        return 0
    olds = [(r["id"], r["bbox"], r) for r in rows.values() if r.get("bbox")]
    used: set[str] = set()
    n = 0
    for col in res.columns or []:
        for r in col.chars or []:
            if r.admit or not r.char:
                continue
            if ((r.evidence or {}).get("decision_trace") or {}).get("reason") not in LIFT_TRACE:
                continue
            if r.provenance in ("human", "seed") or r.channel == "human" or (r.evidence or {}).get("seed"):
                continue
            ds = [d for d in (r.doubts or []) if isinstance(d, str)]
            ev = r.evidence or {}
            if any(d in _HARD or (d.startswith("护栏:") and d not in _GUARD_OK) or "专名" in d or "proper" in d for d in ds) or ev.get("occluded") or "excluded" in ev:
                continue
            nb = boxes.get(r.id)
            if not nb:
                continue
            best, bv = None, 0.0
            for oid, ob, pr in olds:
                if oid in used:
                    continue
                v = iou(nb, ob)
                if v > bv:
                    best, bv = pr, v
            if best is None or bv < MIN_IOU or best.get("char") != r.char:
                continue
            used.add(best["id"])
            r.evidence = {**ev, "prior_admit": {"src": tag, "char": r.char, "channel": best.get("ch"), "provenance": best.get("prov"),
                                                "old_id": best["id"], "iou": round(bv, 3),
                                                "lifted_from": {"doubts": ds, "channel": r.channel}}}
            r.admit, r.channel, r.provenance, r.doubts = True, best.get("ch") or "prior_admit", best.get("prov") or "match", []
            r.pending_reason = r.pending_reason_detail = r.pending_reason_kind = None
            n += 1
    return n
