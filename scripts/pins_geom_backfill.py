#!/usr/bin/env python3
"""给没记列图几何底（`input.column_basis.geom`）的整列钉补 geom（CV2 2026-12-06）。**不自动补**：缺省只列清单，`--write` 才写。

背景：row_segment 重切时，整列钉（manual-cells）按钉子里的 geom 换算到现行列图；没 geom 的老钉子照原坐标套，
列图变了钉框在页面上漂（史記 19／23／25／29 册 p2 的 7 条老钉重切后漂 6–35px）。`row_segment.manual_nogeom: refuse`
（缺省）遇到这种钉拒切本页并列出 书:页:列。本工具两种用法：

  列清单（只读）：   python scripts/pins_geom_backfill.py --workspace <工作区> [--books 19 23]
  补 geom（先看再写）：python scripts/pins_geom_backfill.py --workspace <工作区> --products <钉子当时的产物根> [--books …] [--write]

`--products` 必须是**钉子当时所依的那版产物**（钉子框是在那版列图上画的，通常是写钉子后第一次重切出来的主包）：
工具取这一页这一列的 column_warp 列窗，写成 geom。取错版本＝把错坐标认成对的，所以：只补你能确认列窗没变的钉子；
`--write` 之后重切该页，用 `scripts/pins_geom_backfill.py --check` 对比钉框在新旧产物里的页面位置（最大位移应 ≤0.5px）。
写的是本机数据目录的 manual-cells 分片，之后 `guji db sync` 推库（推库前过 seg_pins_check）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def no_geom_items(items: list[dict], books=None) -> list[dict]:
    """active、没 geom 的整列钉（只读）。layout=free 的钉不算：页面坐标，没有列图几何底。"""
    out = []
    for r in items:
        a = r.get("anchor") or {}
        if r.get("status") != "active" or a.get("col") is None:
            continue
        if books and str(a.get("book")) not in books:
            continue
        if (r.get("expected") or {}).get("layout") == "free":
            continue
        g = (((r.get("input") or {}).get("column_basis") or {}).get("geom"))
        if not isinstance(g, dict):
            out.append(r)
    return out


def geom_from_products(store, book: str, page: int, col: int) -> dict | None:
    """钉子当时那版产物里这一列的几何底；没有产物返回 None。"""
    from open_guji_cv.core.spec import page_key
    from open_guji_cv.steps import column_warp  # noqa: F401 —— 注册产物种类
    from open_guji_cv.steps.row_segment import _geom_of
    wins = store.read(book, "column_warp", page_key(page), "column_windows")
    rec = None if wins is None else wins.column(col)
    if rec is None:
        return None
    return {"v": 1, **_geom_of(rec, wins.page_size[0])}


def with_geom(item: dict, geom: dict, why: str) -> dict:
    new = json.loads(json.dumps(item))
    cb = (new.setdefault("input", {}).get("column_basis") or {})
    cb["geom"] = geom
    new["input"]["column_basis"] = cb
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new["history"] = [*(item.get("history") or []), {"ts": ts, "change": "updated", "why": why}]
    return new


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", help="工作区（缺省读 GUJI_WORKSPACE）")
    ap.add_argument("--books", nargs="*", help="只看这些册")
    ap.add_argument("--ids", nargs="*", help="只处理这些钉子 id（如 01:88:4）")
    ap.add_argument("--products", help="钉子当时的产物根（给了才算补什么）")
    ap.add_argument("--write", action="store_true", help="写回本机 manual-cells 分片（缺省只列）")
    ap.add_argument("--why", default="补几何底 geom（取钉子当时的产物包列窗）", help="写进 history 的理由")
    a = ap.parse_args(argv)
    if a.workspace:
        os.environ["GUJI_WORKSPACE"] = a.workspace
    from open_guji_cv.feedback.lookup import MANUAL_CELLS_SHARD
    from open_guji_cv.gold.store import verdict_store
    path = verdict_store().items_path(MANUAL_CELLS_SHARD)
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []
    todo = no_geom_items(rows, set(a.books) if a.books else None)
    nfree = sum(1 for r in rows if r.get("status") == "active" and (r.get("expected") or {}).get("layout") == "free"
                and (not a.books or str((r.get("anchor") or {}).get("book")) in set(a.books)))
    if nfree:
        print(f"跳过 {nfree} 条 layout=free 的钉（页面坐标，不需要 geom）", file=sys.stderr)
    if a.ids:
        todo = [r for r in todo if r.get("id") in set(a.ids)]
    store = None
    if a.products:
        from open_guji_cv.products.store import ProductStore
        store = ProductStore(Path(a.products))
    print("书\t页\t列\t钉子 id\t结果")
    fixed = {}
    for r in todo:
        an = r["anchor"]
        res = "无 geom"
        if store is not None:
            g = geom_from_products(store, str(an["book"]), int(an["page"]), int(an["col"]))
            if g is None:
                res = "产物包里没有这页这列的 column_warp，不补"
            else:
                res = "可补"
                fixed[r["id"]] = with_geom(r, g, a.why)
        print(f"{an['book']}\t{an['page']}\t{an['col']}\t{r['id']}\t{res}")
    print(f"共 {len(todo)} 条无 geom 的 active 钉" + (f"，可补 {len(fixed)} 条" if store else "（给 --products 才算补什么）"),
          file=sys.stderr)
    if a.write and fixed:
        rows = [fixed.get(r.get("id"), r) for r in rows]
        path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
        print(f"已写回 {path}（{len(fixed)} 条）；重切对页、过 seg_pins_check 再 guji db sync", file=sys.stderr)
    elif fixed:
        print("加 --write 写回（先确认 --products 就是钉子当时那版）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
