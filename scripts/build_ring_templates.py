#!/usr/bin/env python3
"""生成 open_guji_cv/seg/ring_templates.npz：字头圈里单字（二…十、增）的均值模板。

用法：python scripts/build_ring_templates.py <产物根> <册> <字块缓存根> [--out PATH]
  产物根  ＝ 含 <册>/cell_shrink、<册>/char_decide 的目录（`guji products pack fetch` 取回的）
  字块缓存根 ＝ 含 <册>/char_patch/*.png 的目录（`guji cache warm` 生成的 <工作区>/cache）
取法：char_decide 里已放行、字在词表里、字块 125–200px 的大格（圈格）；每类先求均值，再去掉与均值相关 < 0.6 的，重求。
康熙字典第 3 册圈 134 个：增 61、二…十 62 个。「十一」是十压一横、像「土」，流水线认不出，没有已认对的样本，
用 --extra 指定看图确认的格（第 3 册：03:35:3:14、03:61:7:23、03:80:6:19）求均值作整形模板：
  --extra 十一=03:35:3:14,03:61:7:23,03:80:6:19
"""
import argparse
import glob
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.seg.ring_read import _blur, _corr, _fit, ring_ink

VOCAB = set("二三四五六七八九十増增")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("products")
    ap.add_argument("book")
    ap.add_argument("cache")
    ap.add_argument("--extra", action="append", default=[], help="整形模板的看图确认样本：文=格键,格键…（可多次）")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "open_guji_cv" / "seg" / "ring_templates.npz"))
    a = ap.parse_args()
    dec = {}
    for f in glob.glob(f"{a.products}/{a.book}/char_decide/p*.json"):
        for col in json.load(open(f))["char_decide"]["columns"]:
            for it in col["chars"]:
                dec[it["id"]] = it
    feats = defaultdict(list)
    for f in sorted(glob.glob(f"{a.products}/{a.book}/cell_shrink/p*.json")):
        for col in json.load(open(f))["char_index"]["columns"]:
            for ch in col["chars"]:
                x0, y0, x1, y1 = ch["bbox_page"]
                it = dec.get(ch["id"])
                if not (125 <= x1 - x0 <= 200 and 125 <= y1 - y0 <= 200) or not it or not it.get("admit") or it.get("char") not in VOCAB:
                    continue
                im = cv2.imread(f"{a.cache}/{a.book}/char_patch/{ch['patch_key']}.png", 0)
                if im is None:
                    continue
                fi = _fit(ring_ink(im))
                if fi is not None:
                    feats[{"増": "增"}.get(it["char"], it["char"])].append(fi)
    keymap = {}
    for f in sorted(glob.glob(f"{a.products}/{a.book}/cell_shrink/p*.json")):
        for col in json.load(open(f))["char_index"]["columns"]:
            for ch in col["chars"]:
                keymap[ch["id"]] = ch["patch_key"]
    for ex in a.extra:
        name, _, ids = ex.partition("=")
        for cid in ids.split(","):
            im = cv2.imread(f"{a.cache}/{a.book}/char_patch/{keymap[cid]}.png", 0)
            fi = _fit(ring_ink(im)) if im is not None else None
            if fi is not None:
                feats[name].append(fi)
    out = {}
    for k, L in feats.items():
        m = np.mean(L, 0)
        for _ in range(3):
            keep = [x for x in L if _corr(_blur(x), _blur(m)) > 0.6] or L
            m = np.mean(keep, 0)
        out[k] = np.round(np.clip(m, 0, 1) * 255).astype(np.uint8)
        print(k, len(L), len(keep))
    np.savez_compressed(a.out, **out)
    print("写", a.out)


if __name__ == "__main__":
    main()
