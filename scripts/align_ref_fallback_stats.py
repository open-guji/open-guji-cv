#!/usr/bin/env python3
"""整列回退统计（GM4 12-10 要的）：各册 align_ref 里「文本对位与坐标对位都没给参校字」的格有多少、卡在哪。

用法：python scripts/align_ref_fallback_stats.py <产物根> [册 ...] [--tsv out.tsv]
  <产物根> 含 <册>/glyph_match 与 <册>/align_ref（`guji products pack fetch` 解出来的就是）。不给册就扫根下全部册。

每册一行：格数、无参校格数与占比、其中 ①册配置 none 页（目录／篇题）②坐标整列退回（按原因归类）③已锚页但没接上的其它格；
再按 GM4 口径给「建议开页级补位」：无参校占比 ≥3% 或 ≥200 格。已有 `cell_ref_kind` 的产物（补位开着跑的）另报各类格数。
纯读 JSON，不装 torch，一册十几秒。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

PH = set("〓□▣■")


def _reason(s: str) -> str:
    s = re.sub(r"[（(].*", "", s or "").strip()
    return s or "其它"


def book_stats(root: Path, book: str) -> dict:
    gdir, adir = root / book / "glyph_match", root / book / "align_ref"
    tot = noref = 0
    c = Counter()
    kinds = Counter()
    for gf in sorted(gdir.glob("p*.json")):
        af = adir / gf.name
        try:
            gm = json.load(open(gf))["glyph_match"]
            ar = json.load(open(af))["align_ref"] if af.exists() else None
        except (OSError, ValueError, KeyError):
            continue
        have: set[str] = set()
        fb: dict = {}
        none_page = False
        if ar:
            have = {x["id"] for x in ar.get("chars", [])} | {x["id"] for x in ar.get("coord", [])}
            fb = ar.get("coord_fallback") or {}
            none_page = ar.get("ref_kind") == "none" and not ar.get("chars")
            for v in (ar.get("cell_ref_kind") or {}).values():
                kinds[v] += 1
        for col in gm.get("columns", []):
            for ch in col.get("chars", []):
                tot += 1
                if ch["id"] in have:
                    continue
                noref += 1
                if ar is None:
                    c["无 align_ref 产物"] += 1
                elif none_page or ar.get("ref_kind") == "none":
                    c["配置 none 页"] += 1
                elif str(col.get("col")) in fb:
                    c["坐标退回：" + _reason(fb[str(col.get("col"))])] += 1
                else:
                    c["已锚页其它" if ar.get("anchored") else "页未锚定"] += 1
    return {"book": book, "cells": tot, "noref": noref, "frac": (noref / tot if tot else 0.0),
            "reasons": dict(c.most_common()), "cell_ref_kind": dict(kinds),
            "suggest": bool(tot and (noref / tot >= 0.03 or noref >= 200))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root")
    ap.add_argument("books", nargs="*")
    ap.add_argument("--tsv")
    a = ap.parse_args(argv)
    root = Path(a.root)
    books = a.books or sorted(d.name for d in root.iterdir() if (d / "align_ref").is_dir())
    rows = [book_stats(root, b) for b in books]
    print("册\t格数\t无参校\t占比\t建议开补位\t主要卡点")
    for r in rows:
        top = "；".join(f"{k} {v}" for k, v in list(r["reasons"].items())[:4])
        print(f"{r['book']}\t{r['cells']}\t{r['noref']}\t{r['frac']:.1%}\t{'是' if r['suggest'] else '否'}\t{top}")
    if a.tsv:
        Path(a.tsv).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
