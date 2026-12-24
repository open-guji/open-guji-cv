#!/usr/bin/env python3
"""出 v0.1 硬闸②「钉列 pinned_exact」：对生产产物包（带人钉）逐列比切字金标，列出对不上的钉列。

口径（GM2／CV0 12-05）：不是 cut-2d 的 by_pinned.pinned（那个不读人裁、量算法裸切）。用法：

    guji products pack fetch <册> --label <包> --to <根>        # 先把要放行的包解出来
    python3 scripts/pinned_exact.py --bench <dataset>/char-segmentation/cut-bench/<书> \\
        --products <根>/products --data <GUJI_DATA_HOME 数据目录> [--vol-map 02=2]

`--vol-map` 金标册名=钉子册名（如金标写 02、裁决写 2）；可重复。bad 里每列都要先查清：钉错重钉重切、金标错改金标。
"""
import argparse
import json
import sys
from pathlib import Path

from open_guji_cv.eval import cut_bench


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--products", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--vol-map", action="append", default=[], help="钉子册名=金标册名")
    ap.add_argument("--include-ai", action="store_true")
    a = ap.parse_args(argv)
    m = dict(x.split("=", 1) for x in a.vol_map)
    r = cut_bench.pinned_exact(Path(a.bench), Path(a.products), Path(a.data),
                               vol_of=(lambda v: m.get(str(v), str(v))) if m else None, include_ai=a.include_ai)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    p = r["pinned"]
    print(f"pinned_exact {p['exact']}/{p['n']}；未钉 {r['free']['exact']}/{r['free']['n']}；整册 {r['whole']['exact']}/{r['whole']['n']}",
          file=sys.stderr)
    return 0 if p["exact"] == p["n"] and not r["pages_missing"] else 3


if __name__ == "__main__":
    sys.exit(main())
