"""去印章底色前后对照图：看哪一列去坏了，要不要写 `column_warp.seal_keep` 退回原图（做法见 doc/2-切字/去印章底色.md）。

一页出一张 png，左＝原图，右＝去印后（黑＝留下的墨，粉＝去掉的墨），顶上标列号（右起第几列，就是 `seal_keep` 里写的号）。
只读，不改产物；没有压字大印的页跳过。

    python scripts/seal_compare.py 28 -w <工作区> --pages 2,95 --out <目录>
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def overlay(raw: np.ndarray, cleaned: np.ndarray) -> np.ndarray:
    """原图与去印图左右并排（BGR）。"""
    left = np.repeat(raw[:, :, None], 3, 2)
    right = np.repeat(cleaned[:, :, None], 3, 2)
    right[(raw < 128) & (cleaned >= 128)] = (150, 150, 255)
    return np.hstack([left, right])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("book")
    ap.add_argument("-w", "--workspace", required=True)
    ap.add_argument("--pages", required=True, help="页号，逗号分开")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    os.environ["GUJI_WORKSPACE"] = str(Path(a.workspace).resolve())
    import cv2

    from open_guji_cv.core.book import load_book
    from open_guji_cv.core.step import RunContext
    from open_guji_cv.products import kinds as _k  # noqa: F401
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore
    from open_guji_cv.steps.column_warp import ColumnWarpStep
    ctx = RunContext(load_book(a.book), ProductStore(), ImageCache(), log=lambda s: None)
    step = ColumnWarpStep()
    a.out.mkdir(parents=True, exist_ok=True)
    for page in (int(x) for x in a.pages.split(",")):
        raw = ctx.raw_page(page)
        raw = raw if raw.ndim == 2 else cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
        cleaned, model = step._ink_page(ctx, page, raw)
        if not model:
            print(f"{a.book}:{page} 没有压字的大印（或 seal_detect 还没跑），跳过")
            continue
        im, w = overlay(raw, cleaned), raw.shape[1]
        if ctx.has_product("column_windows", page):
            for c in ctx.product("column_windows", page).columns:
                x = w - 1 - (c.left_line.x_at_top + c.right_line.x_at_top) / 2
                for dx in (0, w):
                    cv2.putText(im, str(c.col), (int(x) + dx - 15, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (200, 0, 0), 4)
        f = a.out / f"{a.book}-{page:04d}.png"
        cv2.imencode(".png", im)[1].tofile(str(f))
        print(f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
