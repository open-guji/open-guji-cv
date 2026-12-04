"""列首／列尾字框带没带上下版框线（cut-tb-frame，CV2 2026-12-02）。只读产物，不跑 Step、不动指纹。

Sheldon 12-02 定：字框不应带上下边框，**1px 也算带**。本尺按像素量预测框（不照抄人判标签，框会随算法变）：
每列首格（最小格号，夹注 a/b 都算）看上沿、尾格（最大格号）看下沿，框里从这条边连进来的版框横线行有几行（`seg.end_rule` 的认线，
参数钉在 `RULER`，算法以后调参不改尺子）；≥1 行＝带框。人判标签（dataset `char-segmentation/cut-tb-frame`）只用来校这把尺子
（报尺子与人判的一致率），有就报，没有不影响主指标。

    python -m open_guji_cv.eval.cut_tb_frame --pred <结果目录>/ws [--against <另一结果目录>/ws] [--json out.json]

`pred` 下要有 `products/<册>/cell_shrink/pNNNN.json` 与原图 `data_full/<册>/<页>.png`（殿本 `data_full/qiefen/volNN/`）。

指标：`framed`（带框格数，越少越好）、`framed_rate`、`cells`（列端格数）、`rows_in`（带框格框里线行总数）、印章压着的格单列 `seal_framed` 不进主指标。
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np

from ..seg.end_rule import INK, EndRuleTrimParams, edge_band, frame_rows, tl_box

#: 尺子参数（钉死，与 2026-12-02 cell_shrink.end_rule_trim 缺省同值；算法改参不动这里）
RULER = EndRuleTrimParams()


def page_image(ws: Path, vol: str, page: int) -> Path | None:
    roots = [ws / "data_full" / vol, ws / "data_full" / vol.zfill(2)]
    if vol.isdigit():
        roots.append(ws / "data_full" / "qiefen" / ("vol%02d" % int(vol)))
    for vd in roots:
        for nm in (f"{page}.png", f"{page:02d}.png", f"{page:03d}.png", f"{page:04d}.png"):
            if (vd / nm).exists():
                return vd / nm
    return None


def cell_rows(ink: np.ndarray, bbox, end: str, col_x: tuple[int, int], ref_w: float | None, p: EndRuleTrimParams = RULER) -> int:
    """列端格框里从列端那条边连进来的版框线行数（0＝不带框）。"""
    H, W = ink.shape
    lx0, ya, lx1, yb = tl_box(bbox, W)
    ya, yb = max(0, ya), min(H, yb)
    h = yb - ya
    if h < 8 or lx1 - lx0 < 4:
        return 0
    lo, hi = ((ya - int(p.reach_out * h), ya + int(p.reach_in * h)) if end == "head"
              else (yb - int(p.reach_in * h), yb + int(p.reach_out * h)))
    rows = frame_rows(ink, lo, hi, col_x[0], col_x[1], max(col_x[1] - col_x[0], ref_w or 0), p)
    return len(edge_band(ink, rows, ya, yb, lx0, lx1, end))


def measure(ws: Path, pages: dict[str, set[int]] | None = None) -> dict[str, dict]:
    """结果目录 ws → {格键: {end, rows, seal}}；格键 `册:页:列:head|tail:格[:sub]`。"""
    import cv2
    from ..utils.image_io import imread as cv_imread
    out: dict[str, dict] = {}
    for f in sorted(glob.glob(str(ws / "products" / "*" / "cell_shrink" / "p*.json"))):
        vol = Path(f).parts[-3]
        d = json.loads(Path(f).read_text(encoding="utf-8"))["char_index"]
        page = int(d["page"])
        if pages is not None and page not in pages.get(vol, set()):
            continue
        ip = page_image(ws, vol, page)
        if ip is None:
            continue
        g = cv_imread(str(ip), cv2.IMREAD_GRAYSCALE)
        ink = (g < INK).astype(np.uint8)
        W = ink.shape[1]
        ws_ = sorted(ch["bbox_page"][2] - ch["bbox_page"][0] for c in d["columns"] for ch in c.get("chars") or []
                     if ch.get("bbox_page") and not ch.get("sub") and ch.get("cell_type", "char") == "char")
        ref_w = ws_[len(ws_) // 2] if ws_ else None
        for c in d["columns"]:
            chs = [ch for ch in c.get("chars") or [] if ch.get("bbox_page") and ch.get("cell_type", "char") == "char"]
            if not chs:
                continue
            tl = [tl_box(ch["bbox_page"], W) for ch in chs]
            col_x = (min(t[0] for t in tl), max(t[2] for t in tl))
            smin, smax = min(ch["slot"] for ch in chs), max(ch["slot"] for ch in chs)
            for ch in chs:
                for end in (("head",) if ch["slot"] == smin else ()) + (("tail",) if ch["slot"] == smax else ()):
                    k = f"{vol}:{page}:{c['col']}:{end}:{ch['slot']}" + (f":{ch['sub']}" if ch.get("sub") else "")
                    out[k] = {"end": end, "rows": cell_rows(ink, ch["bbox_page"], end, col_x, ref_w),
                              "seal": "seal_region" in (ch.get("flags") or [])}
    return out


def summarize(m: dict[str, dict]) -> dict:
    body = {k: v for k, v in m.items() if not v["seal"]}
    fr = [k for k, v in body.items() if v["rows"] > 0]
    n = len(body) or 1
    return {"cells": len(body), "framed": len(fr), "framed_rate": round(len(fr) / n, 4),
            "rows_in": int(sum(body[k]["rows"] for k in fr)),
            "head_framed": sum(1 for k in fr if body[k]["end"] == "head"),
            "tail_framed": sum(1 for k in fr if body[k]["end"] == "tail"),
            "seal_cells": len(m) - len(body), "seal_framed": sum(1 for v in m.values() if v["seal"] and v["rows"] > 0)}


def human_agreement(m: dict[str, dict], labels: list[dict]) -> dict | None:
    """人判标签（`label` frame／clean，键同 measure）→ 尺子与人判一致率。"""
    got = [(r["label"], m[r["cell"]]["rows"] > 0) for r in labels if r.get("cell") in m and r.get("label") in ("frame", "clean")]
    if not got:
        return None
    tp = sum(1 for lab, f in got if lab == "frame" and f)
    fp = sum(1 for lab, f in got if lab == "clean" and f)
    fn = sum(1 for lab, f in got if lab == "frame" and not f)
    return {"n": len(got), "agree": round(sum(1 for lab, f in got if (lab == "frame") == f) / len(got), 4),
            "precision": round(tp / (tp + fp), 4) if tp + fp else None, "recall": round(tp / (tp + fn), 4) if tp + fn else None}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pred", type=Path, required=True)
    ap.add_argument("--against", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    m = measure(a.pred)
    r = {"summary": summarize(m)}
    print("现行", r["summary"])
    if a.against:
        o = measure(a.against)
        r["against"] = summarize(o)
        r["worse"] = sorted(k for k in m if k in o and m[k]["rows"] > 0 and o[k]["rows"] == 0)
        r["better"] = sorted(k for k in m if k in o and m[k]["rows"] == 0 and o[k]["rows"] > 0)
        print("对照", r["against"], "变坏", len(r["worse"]), "好转", len(r["better"]))
    if a.json:
        a.json.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
