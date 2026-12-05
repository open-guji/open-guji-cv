"""page-type-special bench 打分口径（自造数据）：点名页算召回，未点名页只数判特殊，cover 不计，缺产物记 missing。"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

from open_guji_cv.eval.benches import layout as L

XS = [100 + 150 * i for i in range(9)]           # 左原点
W, H = 1500, 2700


def _page(kind):
    g = np.full((H, W), 255, np.uint8)
    for x in XS:
        g[100:2600, x:x + 4] = 0
    if kind == "table":
        for y in (500, 900, 1300, 1700, 2100):
            g[y:y + 4, XS[0]:XS[-1]] = 0
    else:
        stop = 1200 if kind == "roster" else 2500
        for a, b in zip(XS[:-1], XS[1:]):
            for y in range(300 if kind == "roster" else 200, stop, 60):
                g[y:y + 40, a + 40:b - 40] = 0
    return g


def _setup(tmp: Path, pages):
    gold, rows = tmp / "items.jsonl", []
    for pg, truth, draw in pages:
        rows.append({"id": f"hs01:{pg}", "anchor": {"book": "hs01", "page": pg}, "status": "active",
                     "expected": {"page_type": truth}, "tags": ["unnamed_default"] if truth == "body" else []})
        if draw is None:
            continue
        raw = tmp / "img"
        raw.mkdir(parents=True, exist_ok=True)
        Image.fromarray(_page(draw)).save(raw / f"{pg}.png")
        bd = tmp / "pred" / "products" / "01" / "border_detect"
        bd.mkdir(parents=True, exist_ok=True)
        borders = {"verticals": [{"x_at_top": W - x} for x in XS],
                   "top": {"y_at_right": 100}, "bottom": {"y_at_right": 2600}}
        (bd / f"p{pg:04d}.json").write_text(json.dumps({"borders": borders}), encoding="utf-8")
    gold.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return SimpleNamespace(book="988g89tszv", vols=["01"], res={"gold": gold, "ws": tmp / "ws"})


def test_special_recall_and_unnamed_flagged(tmp_path, monkeypatch):
    # 原图路径解析（书仓 raw_dir）另有测试，这里直接指到临时目录
    monkeypatch.setattr(L, "raw_path", lambda ctx, vol, page: tmp_path / "img" / f"{page}.png")
    ctx = _setup(tmp_path, [(1, "cover", "body"), (2, "table", "table"), (3, "roster", "roster"),
                            (4, "roster", "body"), (5, "body", "body"), (6, "body", "table"), (7, "table", None)])
    assert L.plan_special(ctx.res["gold"], ctx.book, ["01"]) == {"01": [2, 3, 4, 5, 6, 7]}
    r = L.score_special(ctx, tmp_path / "pred")
    m = r.metrics
    assert m["table_pages"] == 2 and m["table_recall"] == 0.5          # p7 缺产物仍进分母
    assert m["roster_recall"] == 0.5 and m["special_recall"] == 0.5
    assert m["unnamed_pages"] == 2 and m["unnamed_flagged"] == 1 and m["unnamed_flagged_list"] == ["01:6"]
    assert m["missing"] == 1 and r.n == 6
