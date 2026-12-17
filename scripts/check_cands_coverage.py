# -*- coding: utf-8 -*-
"""待审格候选覆盖率体检（CV3，2026-12-17 复盘 P1）：每册 open 待审条目里 doc.cands 非空的比例。

用法：python scripts/check_cands_coverage.py <待审单目录> [--min-rate 0.98] [--json]
  待审单目录＝`<数据目录>/<分支>/<书id>/feedback/lists/pending/<书id>/`（`guji db pull --only feedback/lists/pending/<书id>/` 拉）。
读法：按条目 id 折叠各行（后行覆盖 doc 字段、state 取最后一行），只看 state=open；cands 缺或为空记「缺候选」。
不过门（任一册覆盖率 < --min-rate）退出码 1。3c 缺省开后应接近 100%；缺的多半是产物不全没跑 3c、audit 脚本没挂 cands、或补候选脚本没刷到。
只读，不跑算法、不改库。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def fold(path: Path) -> dict[str, dict]:
    items: dict[str, dict] = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        it = items.setdefault(r["id"], {"doc": {}, "state": None, "cell": r.get("cell")})
        it["doc"].update(r.get("doc") or {})
        if r.get("state"):
            it["state"] = r["state"]
    return items


def coverage(root: Path) -> dict:
    out = {}
    for f in sorted(root.glob("*.items.jsonl")):
        its = fold(f)
        opn = [i for i in its.values() if i["state"] == "open"]
        miss = [i["cell"] for i in opn if not i["doc"].get("cands")]
        out[f.name.removesuffix(".items.jsonl")] = {"open": len(opn), "missing": len(miss), "missing_cells": miss[:20]}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--min-rate", type=float, default=0.98)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cov = coverage(Path(a.root))
    bad = {v: c for v, c in cov.items() if c["open"] and 1 - c["missing"] / c["open"] < a.min_rate}
    tot_o = sum(c["open"] for c in cov.values())
    tot_m = sum(c["missing"] for c in cov.values())
    if a.json:
        print(json.dumps({"by_vol": cov, "open": tot_o, "missing": tot_m}, ensure_ascii=False))
    else:
        print(f"册数 {len(cov)}；open {tot_o}；缺候选 {tot_m}（覆盖 {1 - tot_m / max(tot_o, 1):.3%}）")
        for v, c in sorted(bad.items()):
            print(f"  册 {v}: open {c['open']} 缺 {c['missing']}  例 {c['missing_cells'][:5]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
