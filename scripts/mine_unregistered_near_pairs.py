# -*- coding: utf-8 -*-
"""待审单里反复出现、却没进形近字组登记表的字对（CV3，2026-12-17 复盘 P2）。

读 `<待审单目录>/*.items.jsonl`（`guji db pull --only feedback/lists/pending/<书id>/`），只看 state=open 的条目，
从 doc.pending_reason_detail 取「甲/乙」或「甲>乙」两个单字，查 config/near_groups 登记表里这两字是否已同属一个组；
没同组的按出现次数排序，附原因分布与样例格号。用来替代人工扫待审单挑对（近期全唐文那几轮登记都是人工扫的）。
用法：python scripts/mine_unregistered_near_pairs.py <待审单目录> [<目录> ...] [--top 40] [--min 3] [--json]
只读，不改库、不改登记表；输出是候选，要人定 near／variant 再进 config/near_groups。
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_SKIP = ("seg_", "lib_missing", "garble", "blank", "symbol")      # 切分、缺字、乱码、符号类的 detail 不是字对
_PAIR = re.compile(r"^(\S)[/>](\S)$")


def pairs_of(root: Path):
    for f in sorted(root.glob("*.items.jsonl")):
        items: dict[str, dict] = {}
        for ln in f.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            it = items.setdefault(r["id"], {"doc": {}, "state": None, "cell": r.get("cell")})
            it["doc"].update(r.get("doc") or {})
            if r.get("state"):
                it["state"] = r["state"]
        for it in items.values():
            d = it["doc"]
            rs = str(d.get("pending_reason") or "")
            if it["state"] != "open" or rs.startswith(_SKIP):
                continue
            m = _PAIR.match(str(d.get("pending_reason_detail") or ""))
            if m and m.group(1) != m.group(2):
                yield tuple(sorted(m.groups())), rs, f"{f.name.removesuffix('.items.jsonl')}:{it['cell']}"


def main(argv=None) -> int:
    from open_guji_cv.groups import near_registry
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    reg = near_registry.load()
    cnt: collections.Counter = collections.Counter()
    why: dict = collections.defaultdict(collections.Counter)
    ex: dict = collections.defaultdict(list)
    total = 0
    for root in a.roots:
        for pr, rs, cell in pairs_of(Path(root)):
            total += 1
            ga = {g.id for g in reg.groups_of(pr[0])}
            gb = {g.id for g in reg.groups_of(pr[1])}
            if ga & gb:
                continue
            cnt[pr] += 1
            why[pr][rs] += 1
            if len(ex[pr]) < 3:
                ex[pr].append(cell)
    rows = [{"pair": "".join(p), "n": n, "reasons": dict(why[p]), "cells": ex[p]} for p, n in cnt.most_common() if n >= a.min][:a.top]
    if a.json:
        print(json.dumps({"pair_cells": total, "unregistered_cells": sum(cnt.values()), "top": rows}, ensure_ascii=False))
    else:
        print(f"带字对的 open 格 {total}；其中字对未登记 {sum(cnt.values())}；高频未登记对（≥{a.min}）{len(rows)} 个")
        for r in rows:
            print(f"  {r['pair']}  {r['n']}  {r['reasons']}  例 {r['cells']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
