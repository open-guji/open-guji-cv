# -*- coding: utf-8 -*-
"""旧放行、同格、同字的不退审（`SeedAdmitParams.prior_admit`，缺省关；用户 12-29 18:19 PST 同意）。

重跑换了更严的放行规矩（engine 模式、形近字守卫）后，旧包里已放行、新包里**同一格**（格号相同、框几乎重合）**同一个字**的格，
不该只因规矩变严就退回待审——字没变，只是证据没变化。这一遍在收尾（`_final_gate`）之后、排除名单之前：把这样的格放回去，
通道、provenance 沿用旧包的，`evidence.prior_admit` 记旧包标签、旧通道、旧疑点（可按它整批撤）。

输入 `<prior_admit 目录>/<册>.jsonl`，每行 `{"id","char","bbox":[x0,y0,x1,y1](页坐标),"ch":旧通道,"prov":旧 provenance}`，由 manager
从旧主包的 `char_decide`＋`char_index` 导出（只收 admit=true 且非人裁的格）。

不放回：夹注半格（`a`/`b`）、人裁／种子、有硬疑点（遮挡、排除、护栏、专名、空格／高格上下文）的格；新字≠旧字、格号对不上、框 IoU<`MIN_IOU` 的格
（切分变了就不是同一格）。只升不降，不碰已放行格。"""
from __future__ import annotations

import functools
import json
import os
from pathlib import Path

MIN_IOU = 0.7
_HARD = ("occluded", "excluded", "context_blank_cell", "context_tall_cell")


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
    """`rows`：本页旧放行 {格号: 行}；`boxes`：本页新切分 {格号: bbox_page}。→ 放回的格数。"""
    if not rows:
        return 0
    n = 0
    for col in res.columns or []:
        for r in col.chars or []:
            if r.admit or not r.char or getattr(r, "sub", None) or (r.id or "")[-1:] in ("a", "b"):
                continue
            pr = rows.get(r.id)
            if not pr or pr.get("char") != r.char:
                continue
            if r.provenance in ("human", "seed") or r.channel == "human" or (r.evidence or {}).get("seed"):
                continue
            ds = [d for d in (r.doubts or []) if isinstance(d, str)]
            ev = r.evidence or {}
            if any(d in _HARD or d.startswith("护栏:") or "专名" in d or "proper" in d for d in ds) or ev.get("occluded") or "excluded" in ev:
                continue
            nb, ob = boxes.get(r.id), pr.get("bbox")
            if not nb or not ob or iou(nb, ob) < MIN_IOU:
                continue
            r.evidence = {**ev, "prior_admit": {"src": tag, "char": r.char, "channel": pr.get("ch"), "provenance": pr.get("prov"),
                                                "lifted_from": {"doubts": ds, "channel": r.channel}}}
            r.admit, r.channel, r.provenance, r.doubts = True, pr.get("ch") or "prior_admit", pr.get("prov") or "match", []
            r.pending_reason = r.pending_reason_detail = r.pending_reason_kind = None
            n += 1
    return n
