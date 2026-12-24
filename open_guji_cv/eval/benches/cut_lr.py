"""2 切字·字框左右边带没带界行／版框竖线：bench `cut-lr-frame`（CV2，2026-12-02）。

Sheldon 12-02 定：2b 之后的字框不应带左右边框，**1px 也算带**。金标 dataset `char-segmentation/cut-lr-frame`
（六书 bench 页上探测器挑的疑似格＋对照格，Sheldon 人判带框／没带框，`label` frame／clean，键挂物理坐标 `bbox_page`＋页图 sha）。

字框会随切分改动变，人判的标签只对当时那个框成立，所以打分不照抄标签，而是**按像素量**预测框（`judge`）：
- 带框：框内有一条「长竖线」的像素列——页上 8 连通墨块伸出框上或下 ≥ `EXT_MIN`×框高，且在该列上占框高 ≥ `COL_MIN`，
  落在框左／右外缘 `ZONE` 以内、宽不超 `MAX_W`×页宽，墨块平均线宽（面积／高）≤ `MEAN_W`×页宽（网点底子连成的大块不算）。1px 也算。（金标里人判带框的 28 格、没带框的 162 格用来校这把尺子。）
- 切笔：金标框（人看过的那个框）里、预测框左右之外的非长线墨 > `CUT_AREA`×页宽²（收框吃进字；面积 < `SPECK_AREA`×页宽² 的墨点、断线碎段不算）。
预测框按同页 IoU≥0.5 认领金标框；认不到记 missing。`ok`＝认到、不带框、不切笔。主指标 `frame`（带框格数），护栏切笔 0、翻转变坏 0。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ...steps.cell_shrink import rule_cols_extend
from .. import cut_frame as CF
from ..bench import CUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import cut as C
from .cut_parts import _plan_from, _products, _run_pages, _shard, gold_rows

SHARD = "cut-lr-frame"
ZONE, EXT_MIN, COL_MIN = 0.3, 0.25, 0.4
#: 像素量一律按页图宽（＝半页宽）的比例（Sheldon 12-02 定）；括号里是 1900px 宽时的值。
MAX_W = 0.0074          # 线列最宽（≈14px）
#: 长墨块的平均线宽（面积／高）上限：界行、版框 4–7px；网点底子连成的大块 20 以上（史記 42:2:1:5、42:2:7:6，Sheldon 复核判没带框）
MEAN_W = 0.0063         # （≈12px）
CUT_AREA = 5.5e-6         # 切笔：丢的非线墨面积 > 页宽²×此值（≈20px²）
SPECK_AREA = 8.3e-6       # 小墨点面积 < 页宽²×此值（≈30px²）不算笔画
INK = 128


def _vol_key(v) -> str:
    s = str(v)
    s = s[3:] if s.startswith("vol") else s
    return s.lstrip("0") or "0"


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


class PageInk:
    """一页原图的二值墨与 8 连通标号。"""

    def __init__(self, gray: np.ndarray):
        import cv2
        self.H, self.W = gray.shape[:2]
        self.ink = gray < INK
        _, self.lab, self.st, _ = cv2.connectedComponentsWithStats(self.ink.astype(np.uint8), connectivity=8)

    def img_box(self, b) -> tuple[int, int, int, int]:
        """`bbox_page`（右上原点）→ 原图左上 (x0, y0, x1, y1)，右开。"""
        return (max(0, int(self.W - 1 - b[2])), max(0, int(b[1])), min(self.W, int(self.W - 1 - b[0]) + 1),
                min(self.H, int(b[3]) + 1))

    def long_ids(self, x0, y0, x1, y1) -> list[int]:
        bh = y1 - y0
        out = []
        for l in np.unique(self.lab[y0:y1, x0:x1]):
            if l == 0:
                continue
            _, y, _, h, a = self.st[l]
            if max(y0 - y, y + h - y1, 0) >= EXT_MIN * bh and a / max(1, h) <= MEAN_W * self.W:
                out.append(int(l))
        return out

    def frame_px(self, b) -> tuple[int, str]:
        """预测框里左右外缘的长竖线有几列像素（0＝没带）与哪边（L／R／LR／空）。"""
        x0, y0, x1, y1 = self.img_box(b)
        bw, bh = x1 - x0, y1 - y0
        if bw < 4 or bh < 4:
            return 0, ""
        sub = self.lab[y0:y1, x0:x1]
        z = max(1, int(ZONE * bw))
        px, side = 0, set()
        for l in self.long_ids(x0, y0, x1, y1):
            cols = np.nonzero((sub == l).sum(0) >= COL_MIN * bh)[0]
            if cols.size == 0 or cols[-1] - cols[0] + 1 > MAX_W * self.W:
                continue
            if not rule_cols_extend(self.lab, self.st, l, x0 + int(cols[0]), x0 + int(cols[-1]) + 1, y0, y1, EXT_MIN * bh):
                continue                     # 占高够的列是贴线字的笔画、不是线本身
            if cols[0] < z:
                px = max(px, int((cols < z).sum()))
                side.add("L")
            if cols[-1] >= bw - z:
                px = max(px, int((cols >= bw - z).sum()))
                side.add("R")
        return px, "".join(sorted(side))

    def cut_px(self, gold_b, pred_b) -> int:
        """金标框里、预测框左右之外的非长线墨（上下取两框重叠的行）。"""
        gx0, gy0, gx1, gy1 = self.img_box(gold_b)
        px0, py0, px1, py1 = self.img_box(pred_b)
        y0, y1 = max(gy0, py0), min(gy1, py1)
        if y1 <= y0:
            return 0
        sub = self.lab[y0:y1, gx0:gx1].copy()
        a, b = max(0, px0 - gx0), max(0, min(gx1, px1) - gx0)
        sub[:, a:b] = 0
        ids = self.long_ids(gx0, gy0, gx1, gy1)
        ids += [int(l) for l in np.unique(sub) if l and self.st[l][4] < SPECK_AREA * self.W * self.W]     # 小墨点不算笔画
        bands = [(self.st[l][0], self.st[l][0] + self.st[l][2]) for l in ids if self.st[l][2] <= MAX_W * self.W]
        for l in np.unique(sub):                     # 断线：整块落在某条长线的像素列带里（±2px）的碎段也算线
            if l and int(l) not in ids:
                x, _, w, _, _ = self.st[l]
                if any(x >= a - 2 and x + w <= b + 2 for a, b in bands):
                    ids.append(int(l))
        return int(((sub > 0) & ~np.isin(sub, ids)).sum())


def judge(page: PageInk, gold_b, pred_b) -> dict:
    fp, side = page.frame_px(pred_b)
    cut = page.cut_px(gold_b, pred_b)
    return {"frame_px": fp, "side": side, "cut_px": cut, "frame": fp > 0, "cut": cut > CUT_AREA * page.W * page.W}


def lr_score(rows: list[dict], root: Path, raw_of) -> dict:
    """金标行、产物根、`raw_of(vol, page)`→灰度图 → 逐格判与汇总。"""
    pred = CF.load_pred(root)
    by_page: dict = {}
    for (v, p, col, slot, sub), b in pred.items():
        by_page.setdefault((_vol_key(v), int(p)), []).append(((v, p, col, slot, sub), b))
    cells, pages = {}, {}
    for r in rows:
        k = (_vol_key(r["vol"]), int(r["page"]))
        cand = by_page.get(k) or []
        best = max(cand, key=lambda x: _iou(x[1], r["bbox_page"]), default=None)
        if best is None or _iou(best[1], r["bbox_page"]) < 0.5:
            cells[r["key"]] = {"missing": True, "frame": False, "cut": False, "label": r["label"]}
            continue
        if k not in pages:
            g = raw_of(str(best[0][0]), int(r["page"]))
            pages[k] = PageInk(g) if g is not None else None
        if pages[k] is None:
            cells[r["key"]] = {"missing": True, "frame": False, "cut": False, "label": r["label"]}
            continue
        j = judge(pages[k], r["bbox_page"], best[1])
        cells[r["key"]] = {"missing": False, "label": r["label"], "pred": list(best[1]), **j}
    n = len(cells)
    lab_frame = [c for c in cells.values() if c["label"] == "frame" and not c["missing"]]
    lab_clean = [c for c in cells.values() if c["label"] == "clean" and not c["missing"]]
    m = {"frame": sum(1 for c in cells.values() if c["frame"]),
         "frame_rate": round(sum(1 for c in cells.values() if c["frame"]) / n, 4) if n else None,
         "cut": sum(1 for c in cells.values() if c["cut"]),
         "missing": sum(1 for c in cells.values() if c["missing"]),
         "cells": n,
         "frame_on_gold_frame": sum(1 for c in lab_frame if c["frame"]), "gold_frame": len(lab_frame),
         "frame_on_gold_clean": sum(1 for c in lab_clean if c["frame"]), "gold_clean": len(lab_clean)}
    return {"metrics": m, "cells": cells}


def _raw_of(ctx: BenchCtx):
    import cv2

    from ...utils.image_io import imread
    from ..cut_bench import _raw_dir
    bench = Path(ctx.work) / "bench" / Path(ctx.res["gold"]).name

    def f(vol: str, page: int):
        d = _raw_dir(bench, vol)
        for name in (f"{page}.png", f"{page:02d}.png"):
            if (d / name).is_file():
                return imread(str(d / name), cv2.IMREAD_GRAYSCALE)
        return None
    return f


def _score(ctx: BenchCtx, pred: Path) -> BenchResult:
    rows = gold_rows(ctx, _shard(Path(ctx.res["gold"]), SHARD))
    r = lr_score(rows, _products(pred), _raw_of(ctx))
    items = [{"id": k, "ok": not (c["missing"] or c["frame"] or c["cut"]), **c} for k, c in sorted(r["cells"].items())]
    return BenchResult("cut-lr-frame", ctx.book, list(ctx.vols), r["metrics"], "frame", items=items, n=r["metrics"]["cells"])


_P_LR = _plan_from(SHARD)

register(BenchSpec(
    id="cut-lr-frame", params=CUT_STEPS, title="2 切字·字框左右边带没带界行／版框竖线（1px 也算；按像素量，金标 cut-lr-frame 人判 190 格）",
    steps=("column_band", "cell_shrink"), owner="CV2", gold=dict(C.GOLD), needs=("gold", "config", "code", "raw", "products", "models"),
    primary="frame", run=_run_pages(_P_LR), gold_extra=(f"char-segmentation/{SHARD}",), score=_score,
    guards=(Guard("cut", "max", 0), Guard("flip_worse", "max", 0)), suites=("cut",), plan=_P_LR,
    # 朱楓林集 1 个已知切笔（v0.11.0 首跑起就有；CV2 12-21 看 1 倍原图）：mbj:1:83:4:20「義」，下沿 2px 贴着下版框横条，字脚尖约 21px² 被
    # end_rule_trim 收掉（右边收的 24px 是空白，不是笔画）。≤现值；修好（收框时保字脚）就降回 0
    # 史記 shiji:42:2:2:2「史」的已知 cut=1 已去掉（12-22）：金标框改为 [321.95,197,470,345.96]（dataset #416，原值在 bbox_page_was），
    # 左侧 14px 污点出了框、上沿也不再切「史」顶上竖笔。若史記 cut 又回 1，先看这格再恢复 {"988g3f0wsu": {"cut": 1}}
    guard_overrides={"98y6h42f41": {"cut": 1}}))
