"""两次 char_decide 产物的翻转清单——**按位置对齐，不按格号比**（CV4 2026-12-22，v0.12.12 复核教训）。

为什么：同一列在不同版本里可能取备选列（alt，格号从 1 起）或主列（row_segment 格号），字和顺序一样，格号差一个常数。
按格号比（`flip2`／旧 flips 清单）会把「同一个字」记成这个格号没放、那个格号放了，凭空出审→放、放行字变
（脉经1 抽 8 页：格号口径『审→放 3、字变 31』，位置口径『审→放 0、字变 0』）。

做法：每页每列把 `char_decide` 的格按 (序号, 子格) 排好；两边列长相同＝逐位置比（放→审、审→放、放行字变）；
列长不同（切法变了）整列单列出来，给两边的放行字串，交人看图，不算进数字。格号集不同的列单报「格号变列」。
用法（产物目录＝实验臂目录，下有 <册>/char_decide/pNNNN.json）：
  python -m open_guji_cv.eval.decide_bench.flips_pos <基线臂/册> <对比臂/册> [<对比臂/册> …] [--list]
"""
from __future__ import annotations

import glob
import json
import os
import sys


def _key(cid: str) -> tuple[int, str]:
    from ...utils.cellkey import split_slot
    return split_slot(cid.split(":")[3]) or (0, "")


def columns(root: str) -> dict[tuple[int, int], list[tuple[str, str | None, str | None]]]:
    """{(页, 列): [(格号, 放行字或 None, 通道)]}，按列内位置排序。"""
    out: dict = {}
    for f in sorted(glob.glob(os.path.join(root, "char_decide", "p*.json"))):
        pg = int(os.path.basename(f)[1:5])
        d = json.load(open(f, encoding="utf-8"))["char_decide"]
        for co in d["columns"]:
            cs = co.get("chars") or []
            if not cs:
                continue
            c = int(cs[0]["id"].split(":")[2])
            out[(pg, c)] = [(ch["id"], ch.get("char") if ch.get("admit") else None, ch.get("channel"))
                            for ch in sorted(cs, key=lambda ch: _key(ch["id"]))]
    return out


def compare(base_root: str, arm_root: str) -> dict:
    a, b = columns(base_root), columns(arm_root)
    res = {"列数": len(a), "格号变列": 0, "列长变列": [], "审→放": [], "放→审": [], "放行字变": []}
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k, []), b.get(k, [])
        if [i for i, _, _ in x] != [i for i, _, _ in y]:
            res["格号变列"] += 1
        if len(x) != len(y):
            res["列长变列"].append((k, "".join(c or "·" for _, c, _ in x), "".join(c or "·" for _, c, _ in y)))
            continue
        for (ia, ca, _), (ib, cb, ch) in zip(x, y):
            if ca and not cb:
                res["放→审"].append((ia, ib, ca))
            elif cb and not ca:
                res["审→放"].append((ia, ib, cb, ch))
            elif ca and cb and ca != cb:
                res["放行字变"].append((ia, ib, ca, cb))
    return res


def main(argv: list[str]) -> None:
    show = "--list" in argv
    args = [x for x in argv if x != "--list"]
    base = args[0]
    for arm in args[1:]:
        r = compare(base, arm)
        print(f"{arm}: 列 {r['列数']}，格号变 {r['格号变列']} 列，列长变 {len(r['列长变列'])} 列（切法变，单看）；"
              f"按位置：审→放 {len(r['审→放'])}、放→审 {len(r['放→审'])}、放行字变 {len(r['放行字变'])}")
        if show:
            for kind in ("审→放", "放行字变", "放→审"):
                for row in r[kind]:
                    print("  ", kind, *row)
            for k, sx, sy in r["列长变列"]:
                print("   列长变", k, sx, "→", sy)


if __name__ == "__main__":
    main(sys.argv[1:])
