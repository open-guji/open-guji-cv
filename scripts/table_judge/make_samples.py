"""出判官的训练样本：备选页上照现行 `cell_layout.candidates` 切一遍，与金标框比，切对的是好样本，切错的是坏样本。用法见本目录 README。

种类 `k`：0 金标框（好）、1 切错的候选（坏）、2 不沾任何字的墨（线残段、污点，坏）、3 切对的候选（好）。
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.eval import table_metrics as tm
from open_guji_cv.impl.table import cell_layout, one_char, table_cut

SAME, DIFF = 0.82, 0.6            # 与最像的金标框 IoU 高过前者算切对，低过后者算切错；中间的不用


class _Stop(Exception):
    pass


def _cell_works(gray: np.ndarray, grid: dict) -> list:
    """借 `table_cut` 前半段（定框、去线）拿到各格的墨，走到切字那步就停。"""
    got: list = []

    def take(ws, *_a):
        got.extend(ws)
        raise _Stop
    old, table_cut._cut_lines = table_cut._cut_lines, take
    try:
        table_cut.cut_table_page(gray, grid)
    except _Stop:
        pass
    finally:
        table_cut._cut_lines = old
    return got


def _iou(a, b) -> float:
    return tm.iou((a[0], a[1], a[2] - a[0], a[3] - a[1]), (b[0], b[1], b[2] - b[0], b[3] - b[1]))


def _hardest(boxes: list, m: np.ndarray, em: float, model: str | None, n: int, rnd: random.Random) -> tuple[list, list]:
    """切错的框里，`model` 给分最高的 `n` 个，和其余的（打乱）。没给模型就都算其余的。"""
    if not boxes or not model:
        rnd.shuffle(boxes)
        return [], boxes
    o = np.argsort(-one_char.score(model, [one_char.view(m, q, em) for q in boxes]))
    top, rest = [boxes[i] for i in o[:n]], [boxes[i] for i in o[n:]]
    rnd.shuffle(rest)
    return top, rest


def _cuts(m: np.ndarray, em: float, rnd: random.Random, n: int = 80) -> list:
    """叠在一起的字逐刀试切（`cell_layout.restack`）会遇到的框，随手抽 `n` 个。"""
    out, step = [], max(2, round(cell_layout.STEP * em))
    stacks = cell_layout._stacks_in(m, em)
    for _ in range(n if stacks else 0):
        x0, y0, x1, y1 = rnd.choice(stacks)
        a = y0 + step * rnd.randrange(max(1, (y1 - y0) // step))
        b = min(y1, a + round(rnd.uniform(cell_layout.SHORT, cell_layout.TALL) * em))
        box = cell_layout._tight(m, x0, a, x1, b)
        if box:
            out.append(box)
    return out


def page_samples(gray: np.ndarray, expected: dict, rnd: random.Random, hard: str | None = None):
    """一页 → 逐个 `(窗和倍数, 好坏, 种类)`。`hard`：已有的判官，坏样本一多半挑它看走眼的。"""
    p, W = table_cut.TableCutParams(), gray.shape[1]
    for t in expected["tables"]:
        cells = [c for c in expected["cells"] if c["tab"] == t["tab"]]
        works = {(w.rec.row, w.rec.tier): w for w in _cell_works(gray, tm.gold_grid({"cells": cells}, W))}
        # 字身照实际跑时的口径（`lanes.main_size`）：各格首行字的中位数，注不算
        sides = [max(x[1][2:]) for c in cells for ln in [q for q in c["lines"] if q["chars"]][:1] for x in ln["chars"]]
        em0 = float(np.median(sides)) if sides else 0.0
        for c in cells:
            w = works.get(tuple(c["at"]))
            if "skip" in c or w is None or not sides or not w.sub.any():
                continue
            em = em0 * rnd.uniform(0.85, 1.15)                              # 实际跑时字身是量的，有出入
            U = table_cut.drop_remnants(w.flat(w.sub), em, w.top, w.bot, w.width, table_cut._px(p.band, W), table_cut._px(p.band_thick, W))
            m = cell_layout.drop_bars(np.ascontiguousarray(U[:, ::-1]), em, w.bot - w.top)
            if not m.any():
                continue
            gold = []
            for x0, y0, ww, hh in (x[1] for ln in c["lines"] for x in ln["chars"]):
                y0 -= w.Y0
                d = m.shape[1] - 1 - int(w.xr[int(np.clip(y0 + hh / 2, 0, len(w.xr) - 1))]) - w.X0    # 换到拉直后的坐标
                a, b = max(0, int(round(y0))), max(0, int(round(x0 + d)))
                box = cell_layout._tight(m, b, a, max(0, int(round(x0 + d + ww))), max(0, int(round(y0 + hh))))
                if box and m[box[1]:box[3], box[0]:box[2]].sum() >= 25:
                    gold.append(box)
            bad, stray, good = [], [], []
            for q in [*cell_layout.candidates(m, em), *_cuts(m, em, rnd)]:
                best = max((_iou(q, z) for z in gold), default=0.0)
                if best < DIFF:
                    (bad if best > 0.05 else stray).append(q)
                elif best > SAME:
                    good.append(q)
            rnd.shuffle(good)
            rnd.shuffle(stray)
            n = len(gold)
            top, rest = _hardest(bad, m, em, hard, int(1.5 * n) + 1, rnd)
            line, other = _hardest(stray[:40], m, em, hard, 2, rnd)
            picked = ((0, 1, gold), (3, 1, good[:n]), (1, 0, top + rest[:int((1.2 if hard else 2.7) * n) + 1]), (2, 0, (line + other)[:4]))
            for k, y, qs in picked:
                for q in qs:
                    yield one_char.view(m, q, em), y, k


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gold", type=Path, required=True, help="dataset 仓目录")
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--per-vol", type=int, default=999, help="每册最多用几页")
    ap.add_argument("--only", help="只出这几册，逗号分开，写作 <书id>/<冊>")
    ap.add_argument("--seed", type=int, default=5, help="换一批页")
    ap.add_argument("--skip", default="", help="不用的页，逗号分开，写作 <书id>/<冊>:<頁>；留着看难页分数")
    ap.add_argument("--hard", help="已有的判官模型名：坏样本多挑它看走眼的")
    a = ap.parse_args()
    cv2.setNumThreads(1)
    i, n = map(int, a.shard.split("/"))
    pages = []
    for f in sorted((a.gold / "table").glob("*/pool/*.jsonl")):
        if a.only and f"{f.parts[-3]}/{f.stem}" not in a.only.split(","):
            continue
        rows = [json.loads(s) for s in f.read_text(encoding="utf-8").splitlines()]
        rows = [r for r in rows if f"{f.parts[-3]}/{f.stem}:{r['anchor']['page']}" not in a.skip.split(",")]
        random.Random(a.seed).shuffle(rows)
        pages += [(f"{f.parts[-3]}/{f.stem}", r) for r in rows[:a.per_vol]]
    random.Random(9).shuffle(pages)
    rnd, X, size, y, k, v = random.Random(i), [], [], [], [], []
    for vol, r in pages[i::n]:
        s = r["input"]["image_sha256"]
        gray = cv2.imread(str(a.images / "sha256" / s[:2] / f"{s}.png"), 0)
        if gray is None:
            print("缺图", vol, s[:12], flush=True)
            continue
        for (win, rel), good, kind in page_samples(gray, r["expected"], rnd, a.hard):
            X.append(win)
            size.append(rel)
            y.append(good)
            k.append(kind)
            v.append(vol)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez(a.out / f"{i}.npz", X=np.array(X, np.uint8), size=np.array(size, np.float32), y=np.array(y, np.uint8), k=np.array(k, np.uint8), v=np.array(v))
    print(i, len(X), np.bincount(k), flush=True)


if __name__ == "__main__":
    main()
