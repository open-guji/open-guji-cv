"""表格页指标与 bench 打分（自造数据）：线的漏与多、空行占号、正文注、标准格框往返、缺图与换图。"""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from open_guji_cv.eval import bench as B
from open_guji_cv.eval import table_metrics as tm
from open_guji_cv.eval.benches import table as T

W, H = 1000, 1400


def _cell(at, box, lines):
    kinds = [("blank" if not l else "note" if len(l[0]) > 2 else "main") for l in lines]
    return {"tab": 1, "at": list(at), "box": box, "lines": [{"kind": k, "chars": l} for k, l in zip(kinds, lines)]}


def _expected():
    """两竖栏三横栏：表头一栏；(1,2) 右起「甲乙／空／丙」；(2,2) 正文＋注；其余空。"""
    xs, ys = [(500, 400), (100, 400)], [(100, 200), (300, 500), (800, 500)]
    cells = []
    for s, (x, w) in enumerate(xs, 1):
        for t, (y, h) in enumerate(ys, 1):
            lines = {(1, 1): [[["帝", [650, 150, 80, 80]]]],
                     (1, 2): [[["甲", [800, 320, 80, 80]], ["乙", [800, 420, 80, 80]]], [], [["丙", [600, 320, 80, 80]]]],
                     (2, 2): [[["丁", [400, 320, 80, 80]]], [["注", [300, 320, 60, 60], "note"]]]}.get((s, t), [])
            cells.append(_cell((s, t), [x, y, w, h], lines))
    return {"tables": [{"tab": 1, "box": [100, 100, 800, 1200], "size": [2, 3], "merge": [],
                        "head": {"strips": 0, "tiers": 1}, "join": False}], "cells": cells, "body_cols": []}


def _perfect(exp):
    return [{"box": c["box"], "lines": [{"kind": l["kind"], "chars": [x[1] for x in l["chars"]]} for l in c["lines"]]}
            for c in exp["cells"]]


def test_gold_lines_from_cells():
    g = tm.gold_lines(_expected())
    assert g["v"] == [900, 500, 100]                               # 右→左，含两侧
    assert [s["h"] for s in g["strips"]] == [[300, 800], [300, 800]]


def test_match_lines_one_to_one():
    r = tm.match_lines([100, 200], [105, 108, 260], tol=12)
    assert r["hit"] == 1 and r["miss"] == [200] and r["extra"] == [108, 260] and r["err"] == [5]


def test_grid_page_ok_miss_extra():
    exp = _expected()
    p = tm.gold_lines(exp)
    ok = tm.grid_page(exp, p)
    assert ok["ok"] and ok["cells_iou90"] == ok["cells_at"] == 6
    bad = {"v": p["v"] + [300], "strips": [p["strips"][0], {**p["strips"][1], "h": [300], "cells": p["strips"][1]["cells"][:1]}]}
    r = tm.grid_page(exp, bad)
    assert not r["ok"] and r["v_extra"] == [300] and r["h_miss"] == [[], [800]] and r["h_hit"] == 3
    t = tm.grid_total([ok, r])
    assert t["lines_ok_rate"] == 0.5 and t["h_recall"] == 7 / 8 and t["v_extra"] == 1


def test_grid_page_without_prediction_counts_all_missing():
    r = tm.grid_page(_expected(), tm.pred_grid(None, [0, 0, 1, 1], W))
    assert r["v_hit"] == r["h_hit"] == r["cells_at"] == 0 and not r["ok"]


def test_cut_page_perfect_and_blank_line():
    exp = _expected()
    good = tm.cut_total([tm.cut_page(exp, _perfect(exp))])
    assert good["cell_lines_ok"] == 1 and good["text_cells"] == 3 and good["text_cells_body"] == 2
    assert good["blank_recall"] == 1 and good["char_recall75"] == 1 and good["kind_ok"] == 1 and good["extra_rate"] == 0
    p = _perfect(exp)
    for c in p:                                                     # 现有产物：不出空行、不分正文和注
        c["lines"] = [{"kind": None, "chars": l["chars"]} for l in c["lines"] if l["chars"]]
    r = tm.cut_total([tm.cut_page(exp, p)])
    assert r["cell_lines_ok_n"] == 2 and r["cell_lines_ok_noblank"] == 1
    assert r["blank_recall"] == 0 and r["blank_gold"] == 1 and r["kind_ok"] is None


def test_cut_page_extra_box_in_empty_cell():
    exp = _expected()
    p = _perfect(exp)
    i = next(i for i, c in enumerate(exp["cells"]) if not c["lines"])
    p[i]["lines"] = [{"kind": "main", "chars": [[10, 10, 5, 5]]}]
    r = tm.cut_total([tm.cut_page(exp, p)])
    assert r["empty_dirty"] == 1 and r["cell_lines_ok"] == 1 and r["extra_rate"] == round(1 / 7, 4)


def test_read_page_splits_main_and_note():
    exp = _expected()
    pred = [(g["box"], "錯" if g["c"] == "注" else g["c"]) for g in tm.gold_chars(exp)][1:]   # 漏「帝」
    r = tm.read_total([tm.read_page(exp, pred)])
    assert r["chars"] == 6 and r["main_ok"] == 0.8 and r["note_ok"] == 0 and r["char_ok_boxed"] == 0.8


def _draw(k=1):
    g = np.full((H, W), 255, np.uint8)
    for x in (100, 500, 900):
        g[100:1300, x:x + 4] = 0
    for y in (100, 300, 800, 1296):
        g[y:y + 4, 100:904] = 0
    for c in _expected()["cells"]:
        for l in c["lines"]:
            for ch in l["chars"]:
                x, y, w, h = ch[1]
                g[y:y + h, x:x + 8] = g[y:y + h, x + w - 8:x + w] = 0
                g[y:y + 8, x:x + w] = g[y + h - 8:y + h, x:x + w] = g[y + h // 2 - 4:y + h // 2 + 4, x:x + w] = 0
    return np.kron(g, np.ones((k, k), np.uint8)) if k > 1 else g


@pytest.mark.parametrize("k", [1, 2])
def test_gold_grid_roundtrip_through_real_cutter(k):
    """标准格框经右上原点喂给现有切字再换回来：格框逐格对回，字框落在金标上；图放大一倍也一样。"""
    exp = _expected()
    it = {"input": {"width": W}, "expected": exp}
    o = T.predict(_draw(k), it, judge="")["tables"]["1"]["gold"]
    want = {tuple(c["at"]): c["box"] for c in exp["cells"]}
    assert all(tm.iou(b, c["box"]) > 0.98 for b, c in zip(want.values(), o)) and len(o) == 6
    n = tm.cut_page(exp, o)["n"]
    assert n["hit75"] == n["chars_gold"] == n["chars_pred"] == 6


def _ctx(tmp_path, pages, monkeypatch, sha=None):
    gold = tmp_path / "items.jsonl"
    img = tmp_path / "1.png"
    Image.fromarray(_draw()).save(img)
    import hashlib
    real = hashlib.sha256(img.read_bytes()).hexdigest()
    gold.write_text("\n".join(json.dumps({
        "id": f"t:{p}", "anchor": {"book": "sj08", "page": p}, "status": "active", "label_origin": "vision",
        "input": {"width": W, "height": H, "image_sha256": sha or real}, "expected": _expected()}) for p in pages), encoding="utf-8")
    monkeypatch.setattr(T, "raw_path", lambda ctx, vol, page: img if page == 1 else None)
    return SimpleNamespace(book="988g3f0wsu", vols=["08"], res={"gold": gold}, work=tmp_path, env={}, args={"judge": ""})


def test_bench_missing_page_and_other_image(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, [1, 2], monkeypatch, sha="0" * 64)
    assert T.plan_table(ctx.res["gold"], ctx.book, ["08"]) == {"08": [1, 2]}
    r = T.score_grid(ctx, T.run_grid(ctx))
    assert r.metrics["missing_rate"] == 0.5 and r.metrics["missing_list"] == ["08:2"] and r.metrics["img_mismatch"] == 1
    assert "不是金标那张" in r.reason and [i.get("missing", False) for i in r.items] == [False, True]
    c = T.score_cut(ctx, T.run_cut(ctx))
    assert c.metrics["text_cells"] == 6 and c.metrics["img_mismatch"] == 1 and "e2e_cell_lines_ok" in c.metrics
    assert B.trust_check(B.get("table-cut"), c).status == "failed"            # 缺一半的页不许当通过


def test_bench_same_image(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, [1], monkeypatch)
    assert T.score_cut(ctx, T.run_cut(ctx)).metrics["img_mismatch"] == 0


def test_split_reported_apart(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path, [1], monkeypatch)
    assert "test_cell_lines_ok" not in T.score_cut(ctx, T.run_cut(ctx)).metrics
    f = ctx.res["gold"]
    it = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps(it) + "\n" + json.dumps({**it, "id": "t:v", "split": "test"}), encoding="utf-8")
    m = T.score_cut(ctx, T.run_cut(ctx)).metrics
    assert m["pages"] == 2 and m["test_cell_lines_ok"] == m["cell_lines_ok"]
    ctx.args["split"] = "test"
    assert T.score_grid(ctx, T.run_grid(ctx)).metrics["pages"] == 1


def _one_cell(lines, **kw):
    return {"tables": [{"tab": 1, "box": [0, 0, 100, 100], "head": {"strips": 0, "tiers": 0}}], "cells": [{"tab": 1, "at": [1, 1], "box": [0, 0, 100, 100], "lines": lines, **kw}]}


def test_across_row_equals_one_char_lines():
    """横写一行三字＝三条各一字的短行；读序都对。"""
    b = [[70, 10, 20, 20], [40, 10, 20, 20], [10, 10, 20, 20]]
    exp = _one_cell([{"kind": "main", "dir": "h", "chars": [["一", x] for x in b]}])
    pred = [{"box": [0, 0, 100, 100], "lines": [{"kind": "main", "chars": [x], "char_kinds": ["main"]} for x in b]}]
    c = tm.cut_page(exp, pred)["cells"][0]
    assert c["ok"] and c["ok_read"] and c["ok_boxes"]
    pred[0]["lines"].reverse()
    c = tm.cut_page(exp, pred)["cells"][0]
    assert c["ok"] and not c["ok_read"] and c["ok_boxes"]
    for ln, seg in zip(pred[0]["lines"], (1, 2, 1), strict=True):        # 居中大字自成一段：两段谁先谁后不算错，段内次序仍要对
        ln["seg"] = seg
    assert not tm.cut_page(exp, pred)["cells"][0]["ok_read"]
    pred[0]["lines"].reverse()
    assert tm.cut_page(exp, pred)["cells"][0]["ok_read"]


def test_unchecked_cell_not_scored():
    exp = _one_cell([{"kind": "main", "chars": [["一", [10, 10, 20, 20]]]}], skip="没核上")
    pred = [{"box": [0, 0, 100, 100], "lines": [{"kind": "main", "chars": [[50, 50, 20, 20]], "char_kinds": ["main"]}]}]
    p = tm.cut_page(exp, pred)
    assert not p["cells"] and p["n"]["chars_gold"] == p["n"]["chars_pred"] == 0


def test_merged_cells_have_no_line_inside():
    exp = {"tables": [{"tab": 1, "box": [0, 0, 200, 90], "size": [2, 3], "merge": [{"at": [2, 1], "span": [1, 3]}]}],
           "cells": [{"tab": 1, "at": [1, k], "box": [100, 30 * k - 30, 100, 30], "lines": []} for k in (1, 2, 3)]
           + [{"tab": 1, "at": [2, 1], "box": [0, 0, 100, 90], "lines": []}]}
    g = tm.gold_lines(exp)
    assert g["v"] == [200, 100, 0] and [s["h"] for s in g["strips"]] == [[30, 60], []]
    r = tm.grid_page(exp, {"v": g["v"], "strips": g["strips"]})
    assert r["ok"] and r["cells_at"] == r["cells_gold"] == 4
