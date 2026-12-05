#!/usr/bin/env python3
"""统计各册现行 main 包里带备选列（alt_cols 非空）的页数。

用法：GUJI_WORKSPACE 或 -w 指向工作区，先 `guji products pack fetch <册> --steps char_decide,seed_admit --to <目录>`，
再 `python3 alt_pages_count.py <目录> [<目录>…]`（目录下是 <册>/char_decide|seed_admit/pNNNN.json）。
输出每册「带备选页数／总页数」及页号。旧包（cv<0.9.x）收尾目录叫 seed_admit。
"""
import glob
import json
import os
import sys


def count(root):
    res = {}
    for vol in sorted(os.listdir(root)):
        d = os.path.join(root, vol)
        if not os.path.isdir(d):
            continue
        step = next((s for s in ("char_decide", "seed_admit") if os.path.isdir(os.path.join(d, s))), None)
        if step is None:
            continue
        pages, alt = 0, []
        for f in sorted(glob.glob(os.path.join(d, step, "p*.json"))):
            pages += 1
            try:
                j = json.load(open(f, encoding="utf-8"))
                j = j.get("char_decide") or j.get("seed_admit") or j
                if j.get("alt_cols"):
                    alt.append(int(os.path.basename(f)[1:5]))
            except Exception:
                continue
        res[vol] = (step, pages, alt)
    return res


if __name__ == "__main__":
    tot = 0
    for root in sys.argv[1:]:
        for vol, (step, pages, alt) in count(root).items():
            tot += len(alt)
            print(f"{vol}\t{step}\t{len(alt)}/{pages}\t{','.join(map(str, alt))}")
    print("合计带备选页", tot)
