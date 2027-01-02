"""扫书仓册配置：旧写法 → page_layout → 各步参数，逐字段比（page_layout 第 2 步验收）。

    python scripts/page_layout_roundtrip.py <书仓或其 books 目录>…  [--show N]

只读 yaml，不跑管线。报：册数、来回一遍有差异的册（应为 0）、没翻的（notes）。
"""
from __future__ import annotations

import os
os.environ.setdefault("GUJI_ALLOW_OLD_PAGE_SYNTAX", "1")      # 这两个脚本读的就是改写前的旧写法

import argparse
import collections
import glob
import os
import sys

import yaml

from open_guji_cv.core.page_kinds import fold_layer
from open_guji_cv.core.page_layout_compat import layout_hints_diff, roundtrip_diff


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--show", type=int, default=5)
    a = ap.parse_args(argv)
    files = []
    for r in a.roots:
        d = r if os.path.basename(r.rstrip("/")) == "books" else os.path.join(r, "books")
        files += sorted(glob.glob(os.path.join(d, "*.yaml")))
    n = bad = translated = 0
    notes = collections.Counter()
    errs = []
    for f in files:
        raw = yaml.safe_load(open(f, encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            continue
        n += 1
        try:
            layer = fold_layer(f, raw)
            diffs, nt, layout = roundtrip_diff(layer.get("params") or {})
            if raw.get("layout_hints"):
                diffs += layout_hints_diff(raw["layout_hints"])
                layout = layout or {"hints": True}
        except Exception as e:      # noqa: BLE001 — 报出来，不中断
            errs.append(f"{f}: {type(e).__name__}: {e}")
            continue
        translated += bool(layout)
        for x in nt:
            notes[x] += 1
        if diffs:
            bad += 1
            if bad <= a.show:
                print("DIFF", f, *diffs[:3], sep="\n  ")
    print(f"册 {n}，有页级版面字段翻成 page_layout 的 {translated}，来回有差异 {bad}，出错 {len(errs)}")
    for x, c in notes.most_common():
        print(f"  没翻（{c} 册）：{x}")
    for e in errs[:a.show]:
        print("ERR", e)
    return 1 if bad or errs else 0


if __name__ == "__main__":
    sys.exit(main())
