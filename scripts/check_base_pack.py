#!/usr/bin/env python3
"""底包预检（只读）：交单前判断铺底的包相对本机现行 cv 哪些上游步骤／页已过期（`open_guji_cv/base_check.py`）。

用法（工作区同 cv CLI，`GUJI_WORKSPACE` 或 `-w`）：
  guji products pack fetch <册> -w <ws> [--label L] --to <根>        # 先把底包解到一个目录
  python scripts/check_base_pack.py <册> --base <根> --from char_decide [--pages 1,2,5-9] [--no-size] [--json]

退出码：0 没有过期；1 有过期／尺寸不符（输出里 first_stale_step 就是单子该起跑的步）；2 预检本身出错。
不渲染、不写产物、不动本机产物库；`--no-size` 只比指纹，不读原图。"""
from __future__ import annotations

import argparse
import json
import os
import sys


def _pages(s: str | None) -> list[int] | None:
    if not s:
        return None
    out: list[int] = []
    for part in s.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book")
    ap.add_argument("--base", required=True, help="底包产物根（pack fetch --to 的目录）")
    ap.add_argument("--from", dest="from_step", required=True, help="本单起跑的步")
    ap.add_argument("--pages", help="页，如 1,2,5-9；缺省＝底包里上游产物有的全部页")
    ap.add_argument("--pipeline", help="管线 id，缺省按册")
    ap.add_argument("--no-size", action="store_true", help="不做尺寸核（不读原图）")
    ap.add_argument("--code-ok", action="store_true", help="只因代码／版本变了的页按新鲜算（同 status --code-ok）")
    ap.add_argument("-w", "--workspace", help="工作区（缺省取 GUJI_WORKSPACE）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.workspace:
        os.environ["GUJI_WORKSPACE"] = a.workspace
    from open_guji_cv.base_check import stale_upstream
    try:
        r = stale_upstream(a.book, a.base, a.from_step, _pages(a.pages), check_size=not a.no_size,
                           pipeline_id=a.pipeline, code_ok=a.code_ok)
    except Exception as e:  # noqa: BLE001
        print(f"预检出错：{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(f"册 {r['book']} 自 {r['from_step']} 起：查了 {r['checked']['pages']} 页、{len(r['checked']['steps'])} 个上游步"
              f"{'（含尺寸核）' if r['checked']['size'] else ''}：{'全部新鲜' if r['ok'] else '有过期'}")
        if not r["ok"]:
            print(f"  最早出问题的步：{r['first_stale_step']}；有问题的页 {len(r['stale_pages'])} 页：{r['stale_pages'][:30]}")
        for sid, row in r["steps"].items():
            lists = {k: v for k, v in row.items() if k != "reasons" and v}
            print(f"  {sid}: " + "、".join(f"{k} {len(v)} 页" for k, v in lists.items()) + "；" + "；".join(f"{k}（{n} 页）" for k, n in row["reasons"].items()))
        for pg, diffs in r["size_mismatch"].items():
            print(f"  尺寸不符 p{int(pg):04d}: " + "；".join(f"第{d['col']}列 产物{d['product']}→现算{d['now']}" for d in diffs))
        for pg, why in r["size_unchecked"].items():
            print(f"  尺寸没核 p{int(pg):04d}: {why}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
