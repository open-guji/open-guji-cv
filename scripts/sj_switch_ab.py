"""史記 outer_bar／vline_track 开关 A/B（CV1，2026-11-29）：拿标好的金标页，比「两开关关」与「两开关开」两份 border_detect 产物的界行误差。

金标：标注页导出的 items.jsonl（`id` 形如 `sj05:10`，`expected.vlines[*].pts`）。产物：各自 `<根>/<册>/border_detect/pNNNN.json`
（册号 `sj05` 去掉前缀 `sj` 取 `05`）。误差口径同 layout bench：预测线与金标线按界行次序配对，取沿线 y 采样的 x 偏差最大值，>5px 算不准。

用法：
    python scripts/sj_switch_ab.py --gold items_sj-r2.jsonl --off <关开关产物根> --on <开开关产物根>
产物根的跑法见 doc/1-版面/（`--params '{"border_detect":{"outer_bar":false,"vline_track":false}}'`，GUJI_PRODUCTS_DIR 指向各自目录）。
输出：每页 off／on 不准线条数，翻转清单（变好／变坏），总表。on 不比 off 差才算两开关对史記有益。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

TOL = 5.0


def gold_lines(exp: dict) -> list[list[list[float]]]:
    return [sorted(v["pts"], key=lambda p: p[1]) for v in exp["vlines"]]


def pred_lines(prod: Path, vol: str, page: int) -> list[list[list[float]]] | None:
    f = prod / vol / "border_detect" / f"p{page:04d}.json"
    if not f.exists():
        return None
    b = json.loads(f.read_text(encoding="utf-8"))["borders"]
    top = (b.get("top") or {}).get("y_at_right", 0.0)
    h = b.get("height") or 0
    bot = (b.get("bottom") or {}).get("y_at_right", h)
    out = []
    for v in b["verticals"]:
        xt, s = v["x_at_top"], v.get("slope", 0.0)
        out.append([[xt + s * (y - top), y] for y in (top, bot)])
    return out


def x_at(pts, y):
    a = np.asarray(pts, float)
    return float(np.interp(y, a[:, 1], a[:, 0]))


def line_err(g, p) -> float:
    ys = np.linspace(max(g[0][1], p[0][1]), min(g[-1][1], p[-1][1]), 12)
    if len(ys) == 0 or ys[0] >= ys[-1]:
        return 999.0
    return float(max(abs(x_at(g, y) - x_at(p, y)) for y in ys))


def score(gold, pred) -> tuple[int, int, list[float]]:
    """(不准线数, 金标线数, 每条误差)；线数对不上时多／少的线按不准算。"""
    gs = sorted(gold, key=lambda l: -np.mean([p[0] for p in l]))
    ps = sorted(pred, key=lambda l: -np.mean([p[0] for p in l]))
    errs = []
    for g in gs:
        gx = np.mean([p[0] for p in g])
        if ps:
            q = min(ps, key=lambda l: abs(np.mean([p[0] for p in l]) - gx))
            errs.append(line_err(g, q))
        else:
            errs.append(999.0)
    extra = max(0, len(ps) - len(gs))
    bad = sum(e > TOL for e in errs) + extra
    return bad, len(gs), errs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--off", required=True)
    ap.add_argument("--on", required=True)
    a = ap.parse_args()
    rows = []
    for l in Path(a.gold).read_text(encoding="utf-8").splitlines():
        it = json.loads(l)
        b, pg = it["anchor"]["book"], int(it["anchor"]["page"])
        vol = b[2:]
        g = gold_lines(it["expected"])
        res = {}
        for tag, root in (("off", a.off), ("on", a.on)):
            p = pred_lines(Path(root), vol, pg)
            res[tag] = score(g, p) if p is not None else None
        rows.append((f"{b}:{pg}", res))
    tot = {"off": [0, 0], "on": [0, 0]}
    better, worse = [], []
    print("页\t关:不准/金标线\t开:不准/金标线")
    for k, r in rows:
        if not r["off"] or not r["on"]:
            print(k, "缺产物")
            continue
        for t in tot:
            tot[t][0] += r[t][0]
            tot[t][1] += r[t][1]
        print(f"{k}\t{r['off'][0]}/{r['off'][1]}\t{r['on'][0]}/{r['on'][1]}")
        if r["on"][0] < r["off"][0]:
            better.append(k)
        elif r["on"][0] > r["off"][0]:
            worse.append(k)
    for t in tot:
        n, d = tot[t]
        print(f"[{t}] 不准 {n}/{d} 线，line_ok_rate={1 - n / d:.4f}" if d else f"[{t}] 无页")
    print(f"开比关好 {len(better)} 页：{better}\n开比关差 {len(worse)} 页：{worse}")


if __name__ == "__main__":
    main()
