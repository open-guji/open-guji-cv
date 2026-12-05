"""特殊版式页探测 bench（CV1 2026-12-04）：`detectors/special_page` 对 dataset `page-type-silver/<书>/items.jsonl` 的混淆矩阵。

    python -m open_guji_cv.eval.special_page_bench --gold <dataset>/page-type-silver/hanshu/items.jsonl --ws <工作区>

要求：工作区下有各册原图 `data_full/<册>/<页>.png` 和已跑过的 `products/<册>/border_detect/pNNNN.json`。
银标只有点名页（cover／roster／table）是正向；`unnamed_default` 页只统计「被判成特殊」的数，不计分。
输出指标：表页／目录页召回；点名页判 body（漏）；未点名页判特殊（待看图复核，不是错）。
"""
from __future__ import annotations
import argparse, collections, json
from pathlib import Path

import numpy as np
from PIL import Image

from ..detectors.special_page import classify_special, page_features


def run(gold: Path, ws: Path) -> dict:
    conf: collections.Counter = collections.Counter()
    flagged_unnamed: list[str] = []
    for line in gold.read_text(encoding="utf-8").splitlines():
        o = json.loads(line)
        a = o["anchor"]
        v, p = a["vol"], a["page"]
        bj = ws / "products" / v / "border_detect" / f"p{p:04d}.json"
        img = ws / "data_full" / v / f"{p}.png"
        if not bj.exists() or not img.exists():
            conf[(o["expected"]["page_type"], "nodata")] += 1
            continue
        b = json.loads(bj.read_text(encoding="utf-8"))["borders"]
        gray = np.array(Image.open(img).convert("L"))
        W = gray.shape[1]
        xs = [W - vl["x_at_top"] for vl in b["verticals"]]    # x_at_top：右上原点
        pred = classify_special(page_features(gray, b["top"]["y_at_right"], b["bottom"]["y_at_right"], xs))
        truth = o["expected"]["page_type"]
        conf[(truth, pred)] += 1
        if "unnamed_default" in o.get("tags", []) and pred != "body":
            flagged_unnamed.append(o["id"])
    rec = {}
    for k in ("table", "roster"):
        n = sum(c for (t, _), c in conf.items() if t == k)
        rec[k] = (conf[(k, k)] / n) if n else None
    return {"confusion": {f"{t}->{p}": c for (t, p), c in sorted(conf.items())}, "recall": rec,
            "unnamed_flagged_special": flagged_unnamed}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True, type=Path)
    ap.add_argument("--ws", required=True, type=Path)
    a = ap.parse_args()
    print(json.dumps(run(a.gold, a.ws), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
