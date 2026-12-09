# -*- coding: utf-8 -*-
"""open_set 库内探针（Book 反馈 B6，CV3 2026-12-05）：没有整册产物时，用字形库里**人裁实例**当「判对了的 same 格」，
看 open_set 会把哪些字整批降掉——避讳缺笔形（史記 𤣥、𢎞）一类：库里收的是缺笔形，字体里（库外）只有正字，
图自然更像正字，`lead` 大于阈，被当成库外反证。

    .venv/bin/python scripts/openset_lib_probe.py <glyph.db> [--per-char 4] [--min-human 2] [--lead 0.03] --out probe.json

每个库内字取至多 `--per-char` 个人裁实例（label_status=human）归一后过 r5，与 `open_set` 同口径算 `lead`
（库内字掩码取 glyphs 表 n_confirmed>0，跳过被认成的字的异体）。输出：
- `chars`：每个字的实例数、会被降的实例数、最常见的库外首位字；
- `suspect`：≥半数实例（且 ≥2 个）被同一个库外字压过的字，注明该对是否在 `edges.tsv` 宽松异体边里（`loose`）、
  是否已在生产异体图（`strict`，已在则本来就不会被降，不会出现）。

`suspect` 里 `loose=true` 的就是该补关系边（`config/variants/local_edges.json`）的对；`loose=false` 的是形近但没有任何异体关系的对，
先别补，人看图（它们多半是库里标错了或真的库外字）。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db")
    ap.add_argument("--per-char", type=int, default=4)
    ap.add_argument("--min-human", type=int, default=2, help="至少这么多人裁实例的字才探")
    ap.add_argument("--lead", type=float, default=0.03)
    ap.add_argument("--limit", type=int, default=0, help="只探前 N 个字（试跑用）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    import cv2
    from open_guji_cv.clustering.normalize import normalize_patch
    from open_guji_cv.eval.decide_bench.variant_judge import load_loose_edges, strict_var
    from open_guji_cv.steps.glyph_candidate import _load
    from open_guji_cv.steps.glyph_openset import lead_of, lib_mask, variant_set

    L = _load()
    cnn, mat, chars, index = L["cnn"], L["mat"], L["chars"], L["index"]
    con = sqlite3.connect(a.db)
    lib_chars = [r[0] for r in con.execute("select char from glyphs where n_confirmed>0")]
    in_lib = lib_mask(chars, lib_chars)
    loose = load_loose_edges(ROOT)
    by: dict[str, list[bytes]] = defaultdict(list)
    for label, png in con.execute("select label, patch_png from instances where label_status='human' and label is not null"):
        if label in index and len(by[label]) < a.per_char:
            by[label].append(png)
    todo = [c for c, v in by.items() if len(v) >= a.min_human]
    todo.sort()
    if a.limit:
        todo = todo[:a.limit]
    res: dict[str, dict] = {}
    for n, ch in enumerate(todo):
        norms = []
        for png in by[ch]:
            g = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
            if g is not None:
                norms.append(normalize_patch(g))
        if not norms:
            continue
        E = cnn.embed(norms)
        skip = [i for i in (index.get(c) for c in variant_set(ch)) if i is not None]
        wins = Counter()
        for e in E:
            ev = lead_of(mat @ e, in_lib, index[ch], chars, skip)
            if ev["lead"] is not None and ev["lead"] > a.lead and ev["oos"]:
                wins[ev["oos"][0]] += 1
        res[ch] = {"n": len(E), "demote": int(sum(wins.values())), "top": wins.most_common(3)}
        if n % 500 == 0:
            print(n, "/", len(todo), flush=True)
    suspect = []
    for ch, v in res.items():
        if v["top"]:
            y, k = v["top"][0]
            if k >= 2 and k * 2 >= v["n"]:
                suspect.append({"claim": ch, "oos": y, "k": k, "n": v["n"], "loose": (ch, y) in loose,
                                "strict": strict_var(ch, y)})
    suspect.sort(key=lambda r: (-r["loose"], -r["k"]))
    Path(a.out).write_text(json.dumps({"n_chars": len(res), "lead": a.lead, "n_demote_chars": sum(1 for v in res.values() if v["demote"]),
                                       "suspect": suspect, "chars": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"探 {len(res)} 字；有实例被降的 {sum(1 for v in res.values() if v['demote'])}；疑似批量误降 {len(suspect)}"
          f"（其中宽松异体边 {sum(1 for s in suspect if s['loose'])}）")


if __name__ == "__main__":
    main()
