# -*- coding: utf-8 -*-
"""开书码位覆盖预检（CV3，2026-12-17 复盘 P2）：整理本里有、字形库里没有、书级码位表也没归一的字。

整理本字在字形库没有刻例、又没在 `config/codepoints.yaml` 归一到库里有的字 → 这些格识字时必然「库无」，
要么补库、要么该登记码位（如全唐文 戶→戸：库里只有戸/户，整理本写戶）。本脚本只列清单，不改任何东西。
对每个缺口字给「疑似归并目标」：cv 变体图里语义同字且库里有刻例的字。
用法：python scripts/check_codepoint_coverage.py <整理本.txt ...> --db <glyph.db> [--codepoints <codepoints.yaml>] [--min 3] [--out out.tsv]
整理本只取 CJK 汉字（含扩展区）；--min 出现次数下限（缺省 3，滤掉一次性噪声）。
"""
from __future__ import annotations

import argparse
import collections
import re
import sqlite3
import sys
from pathlib import Path

_CJK = re.compile(r"[㐀-䶿一-鿿𠀀-𲎯豈-﫿]")


def load_codepoints(p: str | None) -> dict[str, str]:
    if not p or not Path(p).is_file():
        return {}
    out = {}
    for ln in Path(p).read_text(encoding="utf-8").splitlines():
        ln = ln.split("#", 1)[0].rstrip()
        m = re.match(r"^\s+(\S):\s*(\S)\s*$", ln)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("texts", nargs="+")
    ap.add_argument("--db", required=True)
    ap.add_argument("--codepoints")
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    cnt: collections.Counter = collections.Counter()
    for t in a.texts:
        cnt.update(_CJK.findall(Path(t).read_text(encoding="utf-8", errors="ignore")))
    c = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    lib = {r[0] for r in c.execute("select char from glyphs")}
    cp = load_codepoints(a.codepoints)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from open_guji_cv.clustering.seeding import simp_pairs
        sp = simp_pairs()
    except Exception:                     # 变体图取不到时只出缺口，不给目标
        sp = {}
    rows = []
    for ch, n in cnt.most_common():
        if n < a.min:
            break
        if ch in lib or cp.get(ch) in lib:
            continue
        guess = [x for x in {sp.get(ch)} if x and x in lib] if isinstance(sp, dict) else []
        rows.append((ch, n, cp.get(ch, ""), "".join(guess)))
    print(f"整理本汉字 {len(cnt)} 种；库有 {sum(1 for ch in cnt if ch in lib)}；缺口（出现≥{a.min}、库无、码位表未归一）{len(rows)} 个")
    for ch, n, mapped, guess in rows[:40]:
        print(f"  {ch}  {n}次  码位表→{mapped or '—'}  疑似归并目标 {guess or '—'}")
    if a.out:
        Path(a.out).write_text("字\t次数\t码位表\t疑似目标\n" + "\n".join("\t".join(map(str, r)) for r in rows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
