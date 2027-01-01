#!/usr/bin/env python3
"""「一二三」数横检查（CV3 2026-12-24，只读）：缺对位的一二三格，字块横数多于书文横数 → 疑书文少数了横（切缺横致错字）。

背景：列首列尾的「二」「三」被切框丢横，识字／定字把图读成「一」「二」，书文被写成少一横的字。
参校本对位得出的字对得上的格不用查；**包里没有对位结果（align_ref 没有该格）的一二三格**才是盲区，
这里用字块（canonical 清边后）数横：横数 > 书文横数（条件 A），且横形状过关（条件 B）→ 命中，列「数横疑错」。
不改字、不写库、不拦发版；命中格交书线按参校本或整列核。精度（12-24 合表，见 ai-team domain/CV/CV3/一二三书文错字规模-1224/）：
A 52%、A＋B 80%（三史＋史記 63 格，书线核）。阈值固定，不要按单本书调。

用法：
  python scripts/check_bars_123.py -w <工作区> <册> [--products <产物根>] [--cache <缓存根>] [--book-text <book-text 的 NN.char.json>]
  python scripts/check_bars_123.py ... --list-pages    只列需要字块的页（先 `guji-cv step cell_shrink <册> --pages …` 把字块出来）
产物根缺省 $GUJI_PRODUCTS_DIR、缓存根缺省 $GUJI_CACHE_DIR；读 <产物根>/<册>/{char_decide,align_ref}/pNNNN.json 与 <缓存根>/<册>/char_patch/。
书文＝char_decide 放行字；给 --book-text 时按「页:列:格」取 book-text 现行字（含人裁落字）。
输出 TSV：册:页:列:格、书文、横数、条件B、判定。判定＝数横疑错／横数同书文／横少于书文（字块仍缺横，归切分）／无字块。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

N123 = "一二三"
BAR_MIN_AREA = 60          # 数「横」的连通域下限（px，256×256 canonical）
BAR_ASPECT = 1.6           # 宽 ≥ 1.6×高
B_MAX_BARS = 3             # 条件 B：横数 ≤ 3
B_BAR_AREA = (200, 2500)   # 条件 B：每条横面积范围
B_SPECK_MAX = 8            # 条件 B：碎屑（面积 8–60）个数 < 8


def count_bars(img) -> tuple[list[int], int]:
    """canonical 灰度图 → (各横的面积, 碎屑数)。"""
    import cv2
    import numpy as np
    b = (np.asarray(img) < 128).astype(np.uint8)
    n, _lab, st, _ = cv2.connectedComponentsWithStats(b, 8)
    bars, specks = [], 0
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area >= BAR_MIN_AREA and w >= BAR_ASPECT * h:
            bars.append(int(area))
        elif 8 <= area < BAR_MIN_AREA:
            specks += 1
    return bars, specks


def shape_ok(bars: list[int], specks: int) -> bool:
    """条件 B：只看横形状。"""
    return (0 < len(bars) <= B_MAX_BARS and min(bars) >= B_BAR_AREA[0] and max(bars) <= B_BAR_AREA[1]
            and specks < B_SPECK_MAX)


def judge(text_char: str, bars: list[int], specks: int) -> str:
    tn = N123.find(text_char) + 1
    n = len(bars)
    if n > tn:
        return "数横疑错" if shape_ok(bars, specks) else "横多但形状不过(B)"
    if n < tn:
        return "横少于书文"
    return "横数同书文"


def _page_files(root: Path, vol: str, step: str):
    d = root / vol / step
    return sorted(d.glob("p[0-9][0-9][0-9][0-9].json")) if d.is_dir() else []


def candidates(prod: Path, vol: str, text_map: dict | None):
    """缺对位的一二三格：[(id, 页, 列, 格号串, 书文)]"""
    out = []
    for f in _page_files(prod, vol, "char_decide"):
        page = int(f.stem[1:])
        d = json.loads(f.read_text(encoding="utf-8")).get("char_decide") or {}
        al = {}
        af = prod / vol / "align_ref" / f.name
        if af.exists():
            for c in (json.loads(af.read_text(encoding="utf-8")).get("align_ref") or {}).get("chars") or []:
                if c.get("align_char"):
                    al[c["id"]] = c["align_char"]
        for col in d.get("columns") or []:
            for c in col.get("chars") or []:
                cid = c["id"]
                key = cid.split(":", 1)[1]
                ch = (text_map or {}).get(key) if text_map else (c.get("char") if c.get("admit") else None)
                if ch in tuple(N123) and cid not in al:
                    p, colno, slot = key.split(":")
                    out.append((cid, page, int(colno), slot, ch))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book")
    ap.add_argument("-w", "--workspace")
    ap.add_argument("--products", default=os.environ.get("GUJI_PRODUCTS_DIR"))
    ap.add_argument("--cache", default=os.environ.get("GUJI_CACHE_DIR"))
    ap.add_argument("--book-text")
    ap.add_argument("--list-pages", action="store_true")
    a = ap.parse_args(argv)
    if not a.products:
        ap.error("要 --products 或 GUJI_PRODUCTS_DIR")
    prod, vol = Path(a.products), a.book
    text_map = None
    if a.book_text:
        doc = json.loads(Path(a.book_text).read_text(encoding="utf-8"))
        text_map = {x["a"]: x["c"] for p in doc.get("pages") or [] for c in p.get("columns") or [] for x in c.get("cells") or []}
    cands = candidates(prod, vol, text_map)
    if a.list_pages:
        print(",".join(str(p) for p in sorted({c[1] for c in cands})))
        return 0
    if not a.cache:
        ap.error("要 --cache 或 GUJI_CACHE_DIR（字块在 <缓存根>/<册>/char_patch/）")
    import cv2
    import numpy as np
    from open_guji_cv.clustering.canonical import canonical_png
    print("册:页:列:格\t书文\t横数\t条件B\t判定")
    hits = 0
    for cid, page, col, slot, ch in cands:
        f = Path(a.cache) / vol / "char_patch" / f"p{page:04d}c{col:02d}s{slot}.png"
        if not f.exists():
            print(f"{cid}\t{ch}\t\t\t无字块")
            continue
        g = cv2.imread(str(f), 0)
        img = cv2.imdecode(np.frombuffer(canonical_png(g, clean=True), np.uint8), 0)
        bars, specks = count_bars(img)
        j = judge(ch, bars, specks)
        hits += j == "数横疑错"
        print(f"{cid}\t{ch}\t{len(bars)}\t{'过' if shape_ok(bars, specks) else '不过'}\t{j}")
    print(f"# 缺对位一二三格 {len(cands)}，数横疑错 {hits}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
