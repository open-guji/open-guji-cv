"""d4 证据一致（CV4，2026-11-28）：第四步 4d（字组）的证据，现役路径（读 3b 看图结论）对本地现算是否逐格一致、本地现算占多少、缺多少。

口径出处：ai-team `domain/CV/A24/decide-bench/substep-baseline-2026-11-28/开开关回放-8方法-殿本-2026-11-28.md`。三件事：

1. **逐格一致率** `evidence_diff(ref_root, act_root)`：参照（A，`group_flow_near_from_3b: []`，全部本地现算）与现役（B，缺省读 3b）两份 char_decide
   产物逐页逐格比全部字段（char、admit、channel、provenance、doubts、完整 evidence）和页级其他键。字节级的比法（比 score 的放行翻转更严）。
2. **本地现算占比** `summarize_trace(trace.jsonl)`：每个方法的判法结果有多少格读 3b、多少本地现算，本地现算再细分：
   `untriggered` 3b 配了但没触发这格｜`alt` 备选切法列（3b 只算主切法）｜`mismatch` 模型指纹与书级参数不一致｜
   `nopack` 没有 3b 产物｜`nomodel` 3b 产物里没有这个方法的模型指纹。追踪由 `d4_trace/sitecustomize.py` 垫片写入（不改 steps 代码）。
3. **证据缺失率** `missing_from_products(root)`：产物里带 `evidence.patch_missing`（读不到字块、`patch_missing=skip` 时跳过了这一路）的格数，
   按方法分。分母是产物全部格。整页没跑出来的是 decide 的 `missing_rate`（缺格），不在这里。

三个函数都只读文件、纯计算，`tests/eval/test_decide_d4_evidence.py` 用自造小数据守住口径。
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

#: 收尾里看图方法的证据键（`seed_admit_shapes` 各遍写进 cell.evidence 的键）
NEAR_KEYS = ("rr_shape", "wu_shape", "hou_shape", "part_shape", "pair_shape", "book_knn", "near_knn", "stroke_veto")
LOCAL_WHY = ("untriggered", "alt", "mismatch", "nopack", "nomodel")
STEPS = ("char_decide", "seed_admit")        # 11-28 起收尾叫 char_decide，旧册还是 seed_admit


def _pages(root: Path) -> dict[str, Path]:
    for st in STEPS:
        fs = sorted(Path(root).glob(f"{st}/p*.json"))
        if fs:
            return {f.name: f for f in fs}
    return {}


def _cells(f: Path) -> tuple[dict, dict]:
    d = json.loads(f.read_text(encoding="utf-8"))
    sa = d.get("char_decide") or d.get("seed_admit") or {}
    cells = {c["id"]: c for col in sa.get("columns") or [] for c in col.get("chars") or []}
    return cells, {k: v for k, v in sa.items() if k != "columns"}


def _field_diff(x: dict, y: dict) -> list[str]:
    out = []
    for k in sorted(set(x) | set(y)):
        if x.get(k) == y.get(k):
            continue
        if k == "evidence":
            ex, ey = x.get("evidence") or {}, y.get("evidence") or {}
            out += [f"evidence.{kk}" for kk in sorted(set(ex) | set(ey)) if ex.get(kk) != ey.get(kk)]
        else:
            out.append(k)
    return out


def evidence_diff(ref_root: Path, act_root: Path, examples: int = 20) -> dict:
    """参照（ref）对现役（act）逐格比。→ {pages, cells, diff_cells, agree_rate, method_cells, method_diff_cells, method_agree_rate,
    page_diff_pages, only_ref, only_act, by_field, examples}。`method_*` 只算任一边带看图方法证据的格（分母更有意义）。"""
    ra, rb = _pages(ref_root), _pages(act_root)
    cells = diff = mcells = mdiff = pdiff = only_a = only_b = 0
    by_field: collections.Counter = collections.Counter()
    ex: list = []
    for name in sorted(set(ra) & set(rb)):
        ca, pa = _cells(ra[name])
        cb, pb = _cells(rb[name])
        only_a += len(set(ca) - set(cb))
        only_b += len(set(cb) - set(ca))
        if pa != pb:
            pdiff += 1
            by_field.update(f"page.{k}" for k in sorted(set(pa) | set(pb)) if pa.get(k) != pb.get(k))
        for cid in sorted(set(ca) & set(cb)):
            x, y = ca[cid], cb[cid]
            cells += 1
            is_m = any(k in (x.get("evidence") or {}) or k in (y.get("evidence") or {}) for k in NEAR_KEYS)
            mcells += is_m
            if x != y:
                fd = _field_diff(x, y)
                diff += 1
                mdiff += is_m
                by_field.update(fd)
                if len(ex) < examples:
                    ex.append({"page": name, "id": cid, "fields": fd})
    rate = lambda a, b: round(1 - a / b, 6) if b else None      # noqa: E731
    return {"pages": len(set(ra) & set(rb)), "cells": cells, "diff_cells": diff, "agree_rate": rate(diff, cells),
            "method_cells": mcells, "method_diff_cells": mdiff, "method_agree_rate": rate(mdiff, mcells),
            "page_diff_pages": pdiff, "only_ref": only_a, "only_act": only_b, "by_field": dict(by_field), "examples": ex}


def summarize_trace(path: Path) -> dict:
    """追踪文件 → {methods: {方法: {cells, 3b, local, local_share, untriggered, alt, mismatch, nopack, nomodel}}, cells, from_3b, local,
    local_share, by_why}。方法名去掉 `(阶段)`（near_knn(near)、near_knn(gap) 并成 near_knn）。没有文件＝空表，不假装 0。"""
    p = Path(path)
    if not p.exists():
        return {"methods": {}, "cells": 0, "from_3b": 0, "local": 0, "local_share": None, "by_why": {}}
    recs = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    why: dict = {}
    for r in recs:
        if r.get("k") == "why":
            why[(r["page"], r["method"].split("(")[0])] = r["why"]
    ms: dict = collections.defaultdict(collections.Counter)
    for r in recs:
        if r.get("k") != "tally":
            continue
        base = r["method"].split("(")[0]
        w = r.get("why") or why.get((r["page"], base))
        c = ms[base]
        c["3b"] += r.get("3b", 0)
        c["alt"] += r.get("alt", 0)
        c[w if w in LOCAL_WHY else "untriggered"] += r.get("local", 0)
    out: dict = {}
    for m, c in sorted(ms.items()):
        loc = sum(c[k] for k in LOCAL_WHY)
        n = c["3b"] + loc
        out[m] = {"cells": n, "3b": c["3b"], "local": loc, "local_share": round(loc / n, 4) if n else None,
                  **{k: c[k] for k in LOCAL_WHY}}
    tot = sum(v["cells"] for v in out.values())
    loc = sum(v["local"] for v in out.values())
    return {"methods": out, "cells": tot, "from_3b": sum(v["3b"] for v in out.values()), "local": loc,
            "local_share": round(loc / tot, 4) if tot else None,
            "by_why": {k: sum(v[k] for v in out.values()) for k in LOCAL_WHY}}


def missing_from_products(root: Path) -> dict:
    """产物里 `evidence.patch_missing` 的格数。→ {cells, missing_cells, missing_rate, by_method}（`patch_missing` 的值是跳过的那一路的名字）。"""
    cells = miss = 0
    by: collections.Counter = collections.Counter()
    for f in _pages(root).values():
        cs, _ = _cells(f)
        cells += len(cs)
        for c in cs.values():
            pm = (c.get("evidence") or {}).get("patch_missing")
            if pm:
                miss += 1
                by.update(str(x) for x in pm)
    return {"cells": cells, "missing_cells": miss, "missing_rate": round(miss / cells, 6) if cells else None, "by_method": dict(by)}


def l2_unavailable_from_products(root: Path) -> dict:
    """文意 L2 编码器没加载上（缺 transformers／权重）而悄悄弃权的格数。→ {cells, l2_unavailable, l2_ran}。
    只数跑过 L2 的格（trail 里有 via 含 ctx_l2 的解法，或带 `l2_unavailable` 标记）：没配 L2 小头、不要文意的书两项都是 0，不误报。"""
    cells = bad = ran = 0
    for f in _pages(root).values():
        cs, _ = _cells(f)
        cells += len(cs)
        for c in cs.values():
            tr = ((c.get("evidence") or {}).get("group") or {}).get("solvers") or []
            hit = [t for t in tr if t.get("l2_unavailable") or t.get("why") == "abstain:no_encoder"]
            if hit:
                bad += 1
            elif any("ctx_l2" in str(t.get("via") or "") for t in tr):
                ran += 1
    return {"cells": cells, "l2_unavailable": bad, "l2_ran": ran}


def l2_metrics(roots: list[Path]) -> dict:
    """bench 指标键 `l2_unavailable`（必须 0；Guard）、`l2_ran`。多册相加。"""
    ms = [l2_unavailable_from_products(r) for r in roots]
    return {"l2_unavailable": sum(x["l2_unavailable"] for x in ms), "l2_ran": sum(x["l2_ran"] for x in ms)}


def d4_metrics(ref_roots: list[Path], act_roots: list[Path], trace: Path | None) -> dict:
    """`decide --arg d4=…` 的指标合并：键前缀 `d4_ev_`。给了参照＋现役才有逐格一致；只有追踪＝只有占比。多册：计数相加后重算比率。"""
    m: dict = {}
    if ref_roots and act_roots:
        parts = [evidence_diff(a, b) for a, b in zip(ref_roots, act_roots)]
        tot = {k: sum(p[k] for p in parts) for k in ("pages", "cells", "diff_cells", "method_cells", "method_diff_cells", "page_diff_pages",
                                                      "only_ref", "only_act")}
        f: collections.Counter = collections.Counter()
        for p in parts:
            f.update(p["by_field"])
        rate = lambda a, b: round(1 - a / b, 6) if b else None      # noqa: E731
        m.update({"d4_ev_cells": tot["cells"], "d4_ev_diff_cells": tot["diff_cells"], "d4_ev_agree_rate": rate(tot["diff_cells"], tot["cells"]),
                  "d4_ev_method_cells": tot["method_cells"], "d4_ev_method_diff_cells": tot["method_diff_cells"],
                  "d4_ev_method_agree_rate": rate(tot["method_diff_cells"], tot["method_cells"]),
                  "d4_ev_page_diff_pages": tot["page_diff_pages"], "d4_ev_only_ref": tot["only_ref"], "d4_ev_only_act": tot["only_act"],
                  "d4_ev_diff_fields": dict(f), "d4_ev_examples": [e for p in parts for e in p["examples"]][:20]})
    if trace is not None:
        t = summarize_trace(trace)
        m.update({"d4_ev_trace_cells": t["cells"], "d4_ev_from_3b": t["from_3b"], "d4_ev_local": t["local"],
                  "d4_ev_local_share": t["local_share"], "d4_ev_local_by_why": t["by_why"], "d4_ev_by_method": t["methods"]})
    if act_roots:
        ms = [missing_from_products(r) for r in act_roots]
        cells = sum(x["cells"] for x in ms)
        miss = sum(x["missing_cells"] for x in ms)
        by: collections.Counter = collections.Counter()
        for x in ms:
            by.update(x["by_method"])
        m.update({"d4_ev_missing_cells": miss, "d4_ev_missing_rate": round(miss / cells, 6) if cells else None,
                  "d4_ev_missing_by_method": dict(by)})
    return m
