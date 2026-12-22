"""表格页适配器探针：一张原图 PNG → 线检 table_grid → 适配器合成列，打印切格数、列数，并画叠图。

用法：python scripts/table_chars_probe.py <页图.png> [--declared] [--out 叠图.jpg]
只读，不写缓存、不改任何产物。"""
from __future__ import annotations

import argparse

import cv2
import numpy as np

from open_guji_cv.impl.table.grid import export
from open_guji_cv.impl.table.table_chars import table_page_chars


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("png")
    ap.add_argument("--declared", action="store_true", help="页被 page_kinds.table 点名（无 table 带时整条带出 band）")
    ap.add_argument("--out")
    a = ap.parse_args()
    g = cv2.imread(a.png, cv2.IMREAD_GRAYSCALE)
    grid = export(g, declared=a.declared)
    res = table_page_chars("probe", 1, g, grid)
    if res is None:
        print("无 table_grid（跳过）", grid.get("error") if isinstance(grid, dict) else None)
        return
    pc, patches = res
    n = sum(len(c.chars) for c in pc.columns)
    print(f"strips={len(grid['strips'])} 列={len(pc.columns)} 字块={n} 贴边={sum('table_touch' in r.flags for c in pc.columns for r in c.chars)}"
          f" 劈合并={sum('table_cross' in r.flags for c in pc.columns for r in c.chars)}")
    if a.out:
        im = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        W = g.shape[1]
        for c in pc.columns:
            for r in c.chars:
                x0, y0, x1, y1 = r.bbox_page
                cv2.rectangle(im, (int(W - 1 - x1), int(y0)), (int(W - 1 - x0), int(y1)), (0, 0, 255), 2)
        cv2.imwrite(a.out, cv2.resize(im, None, fx=.4, fy=.4), [cv2.IMWRITE_JPEG_QUALITY, 72])


if __name__ == "__main__":
    main()
