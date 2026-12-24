#!/usr/bin/env python3
"""版面变更影响闸（CV1 2026-12-22）：发版/改缺省前，在固定页集上比两个 cv 版本（或两组参数）的版面产物。
只告警，不拦发版。页集真源：open-guji-dataset `guards/layout-impact-pages/pages.jsonl`（路径用 --pages-file 或环境变量 GUJI_LAYOUT_IMPACT_PAGES 给）。

接口（release_reports.py import）：
  plan(base, head, why, pages_file=None) -> [交单命令]   两臂＝两个 cv 版本，按册交 rerun 单（--from border_detect --to row_segment，不推 main）
  compare(base_root, head_root, pages=None, shift_px=5.0) -> dict  读两臂存的包（根下直接是 border_detect/、border_detect_gate/、row_segment/，或根下有一层册目录）
      返回：页数、受影响页数、page_type_changed、ncol_changed、shifted（界行位移>shift_px 的页）、nonbody_changed、cells_dropped（下游总格数减少的页）、cells_added、exit_code
      exit_code：0 无影响；1 有影响（正常，要人看）；2 页型被改／非正文页被改／下游总格数减少（须上报）
参数臂（改开关时用）：scripts/ab_isolated.py（--params-a/--params-b），两臂产物根再喂给 compare。
命令行：python3 scripts/layout_impact.py plan --base v0.12.12 --head v0.12.13 [--why …]
        python3 scripts/layout_impact.py compare <base根> <head根> [--pages 1,2,3] [--json out.json]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import shlex
import sys

FROM_STEP, TO_STEP = "border_detect", "row_segment"


def load_pages(pages_file: str | None = None) -> list[dict]:
    p = pages_file or os.environ.get("GUJI_LAYOUT_IMPACT_PAGES")
    if not p:
        raise SystemExit("缺页集：--pages-file 或环境变量 GUJI_LAYOUT_IMPACT_PAGES，指向 open-guji-dataset guards/layout-impact-pages/pages.jsonl")
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def plan(base: str, head: str, why: str, pages_file: str | None = None) -> list[str]:
    """两臂交单命令：每册一条，两臂各一遍。带 change 标签、--no-merge-pages、不推 main、不 promote。"""
    byvol: dict = collections.OrderedDict()
    for r in load_pages(pages_file):
        byvol.setdefault((r["book_id"], str(r["vol"])), []).append(int(r["page"]))
    cmds = []
    for (bid, vol), pgs in byvol.items():
        pages = ",".join(map(str, sorted(set(pgs))))
        for arm, cv in (("base", base), ("head", head)):
            label = f"layout-impact-{arm}-" + re.sub(r"[^0-9A-Za-z]+", "_", cv.lstrip("v")).strip("_")
            argv = ["guji", "job", "submit", "--kind", "rerun", "--book-id", bid, "--book", vol, "--cv", cv,
                    "--from", FROM_STEP, "--to", TO_STEP, "--pages", pages, "--no-merge-pages",
                    "--change", label, "--note", f"layout-impact {arm} {bid}:{vol}", "--why", why]
            cmds.append(" ".join(shlex.quote(a) for a in argv))
    return cmds


def _dir(root: str, step: str) -> str:
    for d in (os.path.join(root, step), *glob.glob(os.path.join(root, "*", step))):
        if os.path.isdir(d):
            return d
    return os.path.join(root, step)


def _load(root, step, pg):
    f = os.path.join(_dir(root, step), f"p{pg:04d}.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None


def _pages(root) -> list[int]:
    return sorted(int(os.path.basename(f)[1:5]) for f in glob.glob(os.path.join(_dir(root, "border_detect"), "p*.json")))


def _lines(d):
    return {l["col"]: l for l in d["line_index"]["lines"]} if d else {}


def _ncells(root, pg):
    d = _load(root, "row_segment", pg)
    if not d:
        return None
    return sum(1 for c in d["cells"]["columns"] for x in c["cells"] if x["kind"] == "char")


def compare(base_root: str, head_root: str, pages=None, shift_px: float = 5.0) -> dict:
    out = {"pages": 0, "changed": 0, "page_type_changed": [], "ncol_changed": [], "shifted": [], "nonbody_changed": [],
           "cells_dropped": [], "cells_added": [], "cells_checked": 0, "shift_px": shift_px}
    want = set(pages) if pages else None
    for pg in sorted(set(_pages(base_root)) & set(_pages(head_root))):
        if want is not None and pg not in want:
            continue
        out["pages"] += 1
        ga, gb = _load(base_root, "border_detect_gate", pg), _load(head_root, "border_detect_gate", pg)
        ma = (ga or {}).get("border_detect_gate_manifest", {}); mb = (gb or {}).get("border_detect_gate_manifest", {})
        la, lb = _lines(_load(base_root, "border_detect", pg)), _lines(_load(head_root, "border_detect", pg))
        ch = False
        if ma.get("page_type") != mb.get("page_type"):
            out["page_type_changed"].append([pg, ma.get("page_type"), mb.get("page_type")]); ch = True
        na = sum(l.get("kind") == "body" for l in la.values()); nb = sum(l.get("kind") == "body" for l in lb.values())
        if na != nb:
            out["ncol_changed"].append([pg, na, nb]); ch = True
        mx = max([max(abs(la[c]["x0"] - lb[c]["x0"]), abs(la[c]["x1"] - lb[c]["x1"])) for c in set(la) & set(lb)] or [0.0])
        if mx > shift_px:
            out["shifted"].append([pg, round(mx, 1)]); ch = True
        ca, cb = _ncells(base_root, pg), _ncells(head_root, pg)
        if ca is not None and cb is not None:
            out["cells_checked"] += 1
            if cb < ca:
                out["cells_dropped"].append([pg, ca, cb]); ch = True      # 下游总格数减少＝整列丢失（pitch_rescue_drop 教训）
            elif cb > ca:
                out["cells_added"].append([pg, ca, cb]); ch = True
        if ma.get("page_type_policy") != "standard" and la != lb:
            out["nonbody_changed"].append(pg); ch = True
        out["changed"] += ch
    out["exit_code"] = 2 if (out["page_type_changed"] or out["nonbody_changed"] or out["cells_dropped"]) else (1 if out["changed"] else 0)
    return out


def summary(res: dict) -> str:
    s = (f"{res['pages']} 页，受影响 {res['changed']} 页：页型变 {len(res['page_type_changed'])}，body 列数变 {len(res['ncol_changed'])}，"
         f"界行位移>{res['shift_px']}px {len(res['shifted'])}，非正文页被改 {len(res['nonbody_changed'])}；")
    s += (f"下游格数比了 {res['cells_checked']} 页，减少 {len(res['cells_dropped'])} 页 {res['cells_dropped'][:10]}，增加 {len(res['cells_added'])} 页"
          if res["cells_checked"] else "下游格数未比（缺 row_segment 产物）")
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("--base", required=True); p.add_argument("--head", required=True)
    p.add_argument("--why", default="layout-impact"); p.add_argument("--pages-file")
    c = sub.add_parser("compare"); c.add_argument("base_root"); c.add_argument("head_root"); c.add_argument("--pages")
    c.add_argument("--shift-px", type=float, default=5.0); c.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        print("\n".join(plan(a.base, a.head, a.why, a.pages_file)))
        return 0
    pages = [int(x) for x in a.pages.split(",")] if a.pages else None
    res = compare(a.base_root, a.head_root, pages, a.shift_px)
    print(summary(res))
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
