# -*- coding: utf-8 -*-
"""scripts/cut_recheck.py：出页前切分复核清单（人钉格按钉框打分、读字没放行的格进清单、1 倍格图）。自己造页，不调模型。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("cut_recheck_script", ROOT / "scripts" / "cut_recheck.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

W, H = 200, 400


def _quad(x0, y0, x1, y1):
    """左上原点框 → 右上原点四角（产物口径）。"""
    a, b = W - 1 - x1, W - 1 - x0
    return [[a, y0], [b, y0], [b, y1], [a, y1]]


def _page():
    """两列各三格：列 1 整列人钉（格里各一块墨，第 3 格空），列 2 自动切。"""
    gray = np.full((H, W), 230, np.uint8)
    for x0 in (120, 40):
        for y0 in (20, 120, 220):
            if (x0, y0) != (120, 220):
                gray[y0 + 20:y0 + 70, x0 + 10:x0 + 35] = 20
    cols = []
    for cno, x0, flags in ((1, 120, ["manual_cells"]), (2, 40, [])):
        cells = [{"slot": i + 1, "sub": None, "kind": "char", "flags": [], "quad_page": _quad(x0, y0, x0 + 45, y0 + 95)}
                 for i, y0 in enumerate((20, 120, 220))]
        cols.append({"col": cno, "flags": flags, "period": 100.0, "cells": cells})
    cols[1]["cells"][1]["flags"] = ["manual"]
    return gray, {"columns": cols}


def test_parse_id():
    assert M.parse_id("2:22:2:7") == ("2", 22, 2, 7, "")
    assert M.parse_id(" 030:92:2:13a\n") == ("030", 92, 2, 13, "a")
    assert M.parse_id("2:22:2") is None and M.parse_id("# 注释") is None


def test_heads_match_model():
    from open_guji_cv.gates import cell_quality as cq
    assert tuple(cq.HEADS) == M.HEADS


def test_pinned_cols_use_pin_box_fitted_to_ink():
    gray, rs = _page()
    cols, metas = M.pinned_cols(gray, rs)
    # 列 1 整列人钉：两格有墨（空的第 3 格不打分）；列 2 只有带 manual 旗的第 2 格
    assert [(cno, [c["slot"] for c in keep]) for cno, keep in metas] == [(1, [1, 2]), (2, [2])]
    assert cols[0]["boxes"][0] == (130, 40, 155, 90)          # 钉框收到框内墨迹，不是外扩的裁图框
    assert cols[1]["boxes"] == [(50, 140, 75, 190)]
    assert all(isinstance(v, int) for b in cols[0]["boxes"] for v in b)
    assert cols[0]["skip"] == [False, False] and cols[0]["period"] == 100.0


def test_page_scores_auto_by_bbox_pinned_by_pin(monkeypatch):
    gray, rs = _page()
    scan = [{"col": 1, "slot": 1, "sub": "", "manual": 1, "max": 0.0, "foreign": 0, "trunc": 0, "merge": 0, "split": 0},
            {"col": 2, "slot": 1, "sub": "", "manual": 0, "max": 0.93, "foreign": 0.1, "trunc": 0.93, "merge": 0, "split": 0}]
    monkeypatch.setattr(M._scan, "scan_page", lambda *a, **k: scan)
    got = M.page_scores("x", gray, {"columns": []}, rs, score_page=lambda net, g, cols: [[[0.1, 0.2, 0.97, 0.0]] * len(c["boxes"])
                                                                                          for c in cols])
    assert got[(2, 1, "")] == {"q": 0.93, "head": "trunc", "basis": "bbox"}
    assert got[(1, 1, "")] == {"q": 0.97, "head": "merge", "basis": "pin"}     # 人钉格不取 scan_page 的 0 分
    assert got[(2, 2, "")]["basis"] == "pin" and (1, 3, "") not in got


def test_page_rows_reasons_and_priority():
    _, rs = _page()
    scores = {(1, 1, ""): {"q": 0.97, "head": "merge", "basis": "pin"}, (1, 2, ""): {"q": 0.5, "head": "trunc", "basis": "pin"},
              (2, 1, ""): {"q": 0.93, "head": "trunc", "basis": "bbox"}, (2, 2, ""): {"q": 0.92, "head": "foreign", "basis": "pin"},
              (2, 3, ""): {"q": 0.01, "head": "foreign", "basis": "bbox"}}
    decide = M.decide_rows({"columns": [{"chars": [{"id": "b:7:1:1", "admit": False, "char": "壺", "doubts": ["库 unsure"]},
                                                   {"id": "b:7:1:2", "admit": False, "char": "畏"},
                                                   {"id": "b:7:2:3", "admit": True, "char": "伯"}]}]})
    rows = {(r["col"], r["slot"]): r for r in M.page_rows(7, rs, scores, decide, {(2, 3, "")}, 0.9, 0.95)}
    assert rows[(1, 1)]["reasons"] == "unadmit,pin" and rows[(1, 1)]["prio"] == "A" and rows[(1, 1)]["manual"] == 1
    assert rows[(1, 1)]["char"] == "壺" and rows[(1, 1)]["doubts"] == "库 unsure"
    # 没放行、自己分不高，但上一格模型分高 → 也排 A
    assert rows[(1, 2)]["reasons"] == "unadmit" and rows[(1, 2)]["q_nb"] == 0.97 and rows[(1, 2)]["prio"] == "A"
    assert rows[(2, 1)]["reasons"] == "cellq" and rows[(2, 1)]["prio"] == "B"
    assert (2, 2) not in rows                                   # 人钉格 0.92 没到 pin_min 0.95
    assert rows[(2, 3)]["reasons"] == "listed" and rows[(2, 3)]["prio"] == "A"   # 点名的格，上一格模型分 0.92
    assert (1, 3) not in rows


def test_listed_cell_with_low_scores_is_c():
    _, rs = _page()
    rows = M.page_rows(7, rs, {}, {}, {(2, 1, "")}, 0.9, 0.95)
    assert [(r["col"], r["slot"], r["reasons"], r["prio"]) for r in rows] == [(2, 1, "listed", "C")]


def test_tile_is_one_to_one_with_neighbours():
    gray, rs = _page()
    t = M.tile(gray, rs, 1, 2, "", pad=4)
    # 上下邻格连本格：高 = 三格 295 行 + 两边留白（上沿留 4、下沿留 4，右闭端 +1 再取整）；左右两幅并排
    assert t.ndim == 3 and 295 <= t.shape[0] <= 310
    assert t.shape[1] == 2 * ((t.shape[1] - 6) // 2) + 6
    raw = t[:, :(t.shape[1] - 6) // 2]
    assert (raw[..., 0] == raw[..., 2]).all()                    # 左幅是原图，没画框
    assert M.tile(gray, rs, 9, 1, "") is None and M.tile(gray, rs, 1, 9, "") is None
