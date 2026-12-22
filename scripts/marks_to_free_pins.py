#!/usr/bin/env python3
"""blind-cut 的 marks.json（segments：char／jiazhu a、b／solo 的页面 y 字界）→ free 版式按列钉（manual-cells，expected.layout=free）。

    # 两路独立盲标一致才钉（逐界偏差 ≤ tol×该行格距、段型和每行字数都相同），一致的取两路平均；不一致的列只报告不钉
    python scripts/marks_to_free_pins.py --book vol10 --marks a.json --marks2 b.json [--tol 0.4] [--no-gap] [--out pins.jsonl] [--write]

    # 只一路（label_origin=vision，不能当验收证据；只给人看或试用）
    python scripts/marks_to_free_pins.py --book vol10 --marks a.json --single --write

`--write` 写进本机裁决表（`verdict_store()`，之后 `guji db sync`）；不给就只出 `--out` 的 jsonl（GoldItem 行）。
格式见 `open_guji_cv/impl/free/free_pin.py`；cell_cut 要册层开 `params.cell_cut.col_pins: true` 才读，改了钉子要从 cell_cut 重跑涉及页。
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def lanes(m: dict):
    """列的标注 → [(段号, 行名, n, bounds)]，按段序；char／solo 一行（行名 c／s），jiazhu 的 a、b 各一行。"""
    out = []
    for si, seg in enumerate(m.get("segments") or []):
        if seg["type"] in ("char", "solo"):
            out.append((si, seg["type"], seg.get("n", 0), list(seg.get("bounds") or [])))
        else:
            for ln in ("a", "b"):
                r = seg.get(ln) or {"n": 0, "bounds": []}
                out.append((si, ln, r.get("n", 0), list(r.get("bounds") or [])))
    return out


def usable(m: dict) -> str | None:
    if m.get("skip"):
        return f"skip：{m['skip']}"
    if m.get("unsure"):
        return "unsure"
    if not m.get("segments"):
        return "没有 segments"
    for si, name, n, b in lanes(m):
        if n and len(b) != n + 1:
            return f"段{si}{name}：n={n} 但 bounds 有 {len(b)} 个"
        if any(y >= y2 for y, y2 in zip(b, b[1:])):
            return f"段{si}{name}：bounds 不递增"
    return None


def merge(m1: dict, m2: dict, tol: float, gap: bool = True) -> tuple[dict | None, str]:
    """两路一致 → 平均后的 segments；否则 (None, 原因)。

    口径同字貫书仓 `经验/bench/vol10-钉列试点-1222/eval3.py`（2026-12-22 与 ZG 对齐）：格距＝两路这一行总跨度的均值÷字数；
    逐界偏差 ≤ tol×格距；`gap` 开（缺省）时，某界相邻的格跨度（任一路）> 1.5 格距，算行内留白（各人贴上贴下不同），这一界不计偏差、取两路平均。"""
    l1, l2 = lanes(m1), lanes(m2)
    if [(s, k, n) for s, k, n, _ in l1] != [(s, k, n) for s, k, n, _ in l2] or \
            [s["type"] for s in m1["segments"]] != [s["type"] for s in m2["segments"]]:
        return None, "段型或每行字数不同"
    worst = 0.0
    avg = {}
    for (s, k, n, b1), (_, _, _, b2) in zip(l1, l2):
        if not n:
            avg[(s, k)] = []
            continue
        pitch = ((b1[-1] - b1[0]) + (b2[-1] - b2[0])) / 2 / n or 1
        for i, (x, y) in enumerate(zip(b1, b2)):
            d = abs(x - y) / pitch
            if gap and d > tol:
                span = [bs[j + 1] - bs[j] for bs in (b1, b2) for j in (i - 1, i) if 0 <= j < n]
                if span and max(span) > 1.5 * pitch:
                    continue
            worst = max(worst, d)
        avg[(s, k)] = [round((x + y) / 2, 1) for x, y in zip(b1, b2)]
    if worst > tol:
        return None, f"字界偏差 {worst:.2f} 格距 > {tol}"
    segs = []
    for si, seg in enumerate(m1["segments"]):
        if seg["type"] in ("char", "solo"):
            segs.append({"type": seg["type"], "n": seg["n"], "bounds": avg[(si, seg["type"])]})
        else:
            segs.append({"type": "jiazhu", **{ln: {"n": (seg.get(ln) or {}).get("n", 0), "bounds": avg[(si, ln)]} for ln in ("a", "b")}})
    return {"segments": segs}, f"一致（最大偏差 {worst:.2f} 格距）"


def to_cells(m: dict) -> list[dict]:
    """segments → manual-cells 格表（free 版式：页面 y；x0／x1 写占位 0／1，只为过通用格式检查）。"""
    cells, slot = [], 1
    for seg in m["segments"]:
        if seg["type"] in ("char", "solo"):
            kind = "char" if seg["type"] == "char" else "jiazhu_solo"
            b = seg.get("bounds") or []
            for i in range(seg.get("n", 0)):
                cells.append({"slot": slot, "sub": None, "kind": kind, "y0": b[i], "y1": b[i + 1], "x0": 0, "x1": 1})
                slot += 1
        else:
            na, nb = (seg.get("a") or {}).get("n", 0), (seg.get("b") or {}).get("n", 0)
            for ln, kind in (("a", "jiazhu_a"), ("b", "jiazhu_b")):
                r = seg.get(ln) or {}
                for i in range(r.get("n", 0)):
                    cells.append({"slot": slot + i, "sub": ln, "kind": kind, "y0": r["bounds"][i], "y1": r["bounds"][i + 1], "x0": 0, "x1": 1})
            slot += max(na, nb)
    return cells


def item(book: str, key: str, cells: list[dict], origin: str, why: str) -> dict:
    page, col = (int(x) for x in key.split(":"))
    return {"id": f"{book}:{page}:{col}", "anchor": {"book": book, "page": page, "col": col}, "status": "active",
            "label_origin": origin, "expected": {"layout": "free", "cells": cells}, "input": {}, "source_events": [],
            "history": [{"ts": "", "change": "created", "why": why}]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--book", required=True)
    ap.add_argument("--marks", required=True)
    ap.add_argument("--marks2")
    ap.add_argument("--single", action="store_true", help="只一路也出钉子（label_origin=vision）")
    ap.add_argument("--tol", type=float, default=0.4)
    ap.add_argument("--no-gap", action="store_true", help="关掉行内留白宽容（严格逐界）")
    ap.add_argument("--out")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--why", default="AI 盲标按列钉字界")
    a = ap.parse_args()
    m1 = json.loads(Path(a.marks).read_text(encoding="utf-8"))
    m2 = json.loads(Path(a.marks2).read_text(encoding="utf-8")) if a.marks2 else None
    if m2 is None and not a.single:
        ap.error("要给 --marks2（两路一致才钉），或明说 --single")
    items, report = [], {"pinned": [], "skipped": {}}
    for key, m in m1.items():
        why = usable(m)
        if why:
            report["skipped"][key] = why
            continue
        if m2 is not None:
            if key not in m2 or usable(m2[key]):
                report["skipped"][key] = "第二路缺这一列或不可用"
                continue
            merged, note = merge(m, m2[key], a.tol, gap=not a.no_gap)
            if merged is None:
                report["skipped"][key] = note
                continue
            items.append(item(a.book, key, to_cells(merged), "consensus", a.why + "（两路一致）"))
        else:
            items.append(item(a.book, key, to_cells(m), "vision", a.why + "（单路，未复核）"))
        report["pinned"].append(key)
    from open_guji_cv.impl.free.free_pin import check_free_cells
    for it in items:
        bad = check_free_cells(it["expected"]["cells"])
        if bad:
            print(f"✗ {it['id']}：{'；'.join(bad)}", file=sys.stderr)
            return 2
    if a.out:
        Path(a.out).write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    if a.write:
        from open_guji_cv.feedback.lookup import MANUAL_CELLS_SHARD
        from open_guji_cv.gold.item import GoldItem
        from open_guji_cv.gold.store import verdict_store
        add, upd = verdict_store().upsert(MANUAL_CELLS_SHARD, [GoldItem.model_validate(i) for i in items], why=a.why)
        print(f"写入裁决表 {MANUAL_CELLS_SHARD}：新增 {add}、更新 {upd}（之后 guji db sync）")
    print(f"钉 {len(report['pinned'])} 列，不钉 {len(report['skipped'])} 列")
    for k, v in report["skipped"].items():
        print(f"  不钉 {k}：{v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
