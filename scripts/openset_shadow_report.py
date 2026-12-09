# -*- coding: utf-8 -*-
"""3a 库外反证（`glyph_match.open_set`）整册影子报告（Book 反馈 B6，CV3 2026-12-05）。

开 `open_set.enforce` 之前先看这份：整册上它到底降了多少格、其中多少是**误降**（整理本字＝被认成的字）、
多少是**救回**（整理本字≠被认成的字）、避讳缺笔形等「库里收的是异体形、字体里只有正字」的误降有几对。
读的是 `glyph_match` 产物里的 `open_set` 证据（`enforce: false` 影子或 `enforce: true` 都带），
不改任何产物、不碰库。

    GUJI_PRODUCTS_DIR=<产物根> .venv/bin/python scripts/openset_shadow_report.py <book> --pages 1-120 \
        [--leads 0.03,0.05,0.08] [--out report.md] [--json report.json]

判定口径（每格，对每个阈 `lead > thr`）：
- 参照字取 `align_ref`（整理本对位，过采信闸的位）；没有参照字的格记「无参照」，不进误降／救回比。
- **误降**：参照字＝被认成的字（claim）。库里这个字判对了，降了是白降（人审多一格）。
- **救回**：参照字≠claim，且 claim 不是参照字的异体。降了是对的（库外误认被拦）。
- **救回（异体）**：参照字≠claim 但两者是异体（`variants.are_variants`）——不算真误认，不算救回也不算误降，单列。
- 误降里把 (claim, oos 首位) 是否在 `edges.tsv` 的宽松异体边（生产异体图之外）里单独数：这类就是避讳缺笔形一族
  （史記 𤣥↔玄、𢎞↔弘），要补关系边（`config/variants/local_edges.json`）才不会被降。逐对列在报告末尾。

**净收益** ＝ 救回 − 误降（单位：格；一格误降＝多一格人审，一格救回＝少一个库外错放）。救回很少而误降多时别开。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]


def _pages(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        lo, _, hi = part.strip().partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def collect(store, book: str, pages: list[int]) -> list[dict]:
    """逐格：{id, claim, oos, lead, ref, demoted}。只收带 `open_set` 证据的格。"""
    from open_guji_cv.core.spec import page_key
    rows: list[dict] = []
    for pg in pages:
        key = page_key(pg)
        pm = store.read(book, "glyph_match", key, "glyph_match")
        if pm is None:
            continue
        ref: dict[str, str] = {}
        try:
            aref = store.read(book, "align_ref", key, "align_ref")
            if aref is not None and aref.anchored:
                ref = {c.id: c.align_char for c in aref.chars if c.align_char}
        except Exception:                      # noqa: BLE001
            ref = {}
        for col in list(pm.columns) + list(getattr(pm, "alt_columns", None) or []):
            for r in col.chars:
                os_ = r.open_set
                if not os_:
                    continue
                oos = os_.get("oos") or [None, None]
                rows.append({"id": r.id, "claim": os_.get("claim") or r.char, "oos": oos[0],
                             "lead": float(os_.get("lead") or 0.0), "ref": ref.get(r.id),
                             "demoted": bool(os_.get("demoted"))})
    return rows


def classify(row: dict, strict_var, loose_var) -> str:
    claim, ref = row["claim"], row["ref"]
    if not ref:
        return "无参照"
    if ref == claim:
        return "误降"
    if strict_var(claim, ref):
        return "救回(异体)"
    return "救回"


def summarize(rows: list[dict], leads: list[float], strict_var, loose_var) -> dict:
    out: dict = {"n_cells": len(rows), "by_lead": {}}
    for thr in leads:
        hit = [r for r in rows if r["lead"] > thr]
        cnt = Counter(classify(r, strict_var, loose_var) for r in hit)
        wrong = [r for r in hit if classify(r, strict_var, loose_var) == "误降"]
        loose_pairs = Counter((r["claim"], r["oos"]) for r in wrong
                              if r["oos"] and loose_var(r["claim"], r["oos"]))
        cnt_loose = sum(loose_pairs.values())
        out["by_lead"][str(thr)] = {
            "would_demote": len(hit), "误降": cnt["误降"], "救回": cnt["救回"],
            "救回(异体)": cnt["救回(异体)"], "无参照": cnt["无参照"],
            "净收益": cnt["救回"] - cnt["误降"],
            "误降中宽松异体边(缺笔形类)": cnt_loose,
            "缺笔形类对数": len(loose_pairs),
            "缺笔形类明细": [[a, b, n] for (a, b), n in loose_pairs.most_common()],
            "误降Top对": [[a, b, n] for (a, b), n in Counter((r["claim"], r["oos"]) for r in wrong).most_common(15)],
        }
    return out


def render(book: str, s: dict) -> str:
    L = [f"# open_set 整册影子 · {book}", "", f"带 open_set 证据的 same 格：{s['n_cells']}", "",
         "| lead 阈 | 会降 | 误降 | 救回 | 救回(异体) | 无参照 | 净收益 | 误降里缺笔形类 |",
         "|---|---|---|---|---|---|---|---|"]
    for thr, v in s["by_lead"].items():
        L.append(f"| {thr} | {v['would_demote']} | {v['误降']} | {v['救回']} | {v['救回(异体)']} | {v['无参照']} "
                 f"| {v['净收益']} | {v['误降中宽松异体边(缺笔形类)']}（{v['缺笔形类对数']} 对） |")
    first = next(iter(s["by_lead"].values()), None)
    if first:
        L += ["", "## 误降 Top 对（阈取第一档）", ""]
        L += [f"- {a}→{b}：{n}" for a, b, n in first["误降Top对"]] or ["- 无"]
        L += ["", "## 缺笔形类（宽松异体边、不在生产异体图）逐对", ""]
        L += [f"- {a}↔{b}：{n}" for a, b, n in first["缺笔形类明细"]] or ["- 无"]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("book")
    ap.add_argument("--pages", required=True)
    ap.add_argument("--leads", default="0.03,0.05,0.08")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.eval.decide_bench.variant_judge import make_loose_only, strict_var
    from open_guji_cv.products.store import ProductStore
    rows = collect(ProductStore(), a.book, _pages(a.pages))
    s = summarize(rows, [float(x) for x in a.leads.split(",")], strict_var, make_loose_only(ROOT))
    md = render(a.book, s)
    print(md)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
