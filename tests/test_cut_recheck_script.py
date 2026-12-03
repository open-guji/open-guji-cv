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


def _char_index():
    """列 1 三格的字块（右上原点 bbox_page）：比切行的格小一圈。"""
    def bb(x0, y0, x1, y1):
        return [W - 1 - x1, y0, W - 1 - x0, y1]
    return {"columns": [{"col": 1, "chars": [{"slot": 1, "sub": None, "bbox_page": bb(130, 40, 154, 89)},
                                             {"slot": 2, "sub": None, "bbox_page": bb(130, 140, 154, 189)}]}]}


def test_tile_draws_char_blocks_from_bbox_page():
    gray, rs = _page()
    t = M.tile(gray, rs, _char_index(), 1, 2, "", pad=4)
    half = (t.shape[1] - 6) // 2
    raw, ov = t[:, :half], t[:, half + 6:]
    assert (raw[..., 0] == raw[..., 2]).all()                    # 左幅是原图，没画框
    # 裁的范围 = 上一格字块 ∪ 本格切行的格：x 从 120−4 起、y 从 40−4 起；红框画在本格字块 bbox_page 上（不是切行的格）
    x0, y0 = 120 - 4, 40 - 4
    assert tuple(ov[140 - y0, 140 - x0]) == (0, 0, 255) and tuple(ov[189 - y0, 140 - x0]) == (0, 0, 255)
    assert tuple(ov[40 - y0, 140 - x0]) == (255, 0, 0)            # 上一格字块蓝框
    assert tuple(ov[120 - y0, 140 - x0]) == (0, 160, 0)           # 本格切行的格绿线
    # 字块被清空的格（char_index 里没有）只有绿框，仍出图
    t3 = M.tile(gray, rs, _char_index(), 1, 3, "", pad=4)
    assert t3 is not None and not ((t3[..., 2] == 255) & (t3[..., 0] == 0) & (t3[..., 1] == 0)).any()
    assert M.tile(gray, rs, None, 9, 1, "") is None and M.tile(gray, rs, None, 1, 9, "") is None


def test_gate_hits_only_foreign_ink():
    man = {"columns": [{"col": 2, "cells_foreign": [{"slot": 6, "sub": None, "hits": ["cell_foreign_ink"], "nb": 0.23},
                                                    {"slot": 18, "sub": "b", "hits": ["cell_frame_ink"], "nb": 0.0}]}]}
    assert M.gate_hits(man) == {(2, 6, ""): 0.23} and M.gate_hits(None) == {}


def test_heur_page_cross_size_gate():
    gray, rs = _page()
    gray[108:126, 55:65] = 20          # 列 2：一笔竖画穿过第 1 格下界线（y=115）与第 2 格上界线（y=120）
    gray[240:290, 50:75] = 230         # 列 2 第 3 格：擦掉原来的墨，只留矮矮一块
    gray[250:260, 50:75] = 20
    h = M.heur_page(gray < 128, rs, {(1, 1, ""): 0.2})
    assert h[(2, 1, "")]["h"] == 1.0 and "cross" in h[(2, 1, "")]["why"]      # 线上墨宽 10/37 ≥ 0.10
    assert "cross" in h[(2, 2, "")]["why"]
    assert h[(2, 3, "")]["h"] == 1.0 and "size" in h[(2, 3, "")]["why"]       # 墨高 0.1 格距，矮于 0.62
    assert h[(1, 1, "")]["h"] == 1.0 and h[(1, 2, "")]["why"].startswith("gate:0.20")  # 本格与邻格带闸旗
    assert (1, 3, "") in h and h[(1, 3, "")]["why"] == ""                     # 空格：没墨不记 size，离带旗的格两格远


def test_no_model_priority_by_h():
    _, rs = _page()
    decide = M.decide_rows({"columns": [{"chars": [{"id": "b:7:2:1", "admit": False, "char": "甲"},
                                                   {"id": "b:7:2:3", "admit": False, "char": "乙"}]}]})
    heur = {(2, 1, ""): {"h": 0.8, "why": "gate:0.16"}, (2, 3, ""): {"h": 0.2, "why": ""}}
    rows = {(r["col"], r["slot"]): r for r in M.page_rows(7, rs, {}, decide, set(), 0.9, 0.95, heur, 0.7)}
    assert rows[(2, 1)]["prio"] == "A" and rows[(2, 1)]["h"] == 0.8 and rows[(2, 1)]["h_why"] == "gate:0.16"
    assert rows[(2, 3)]["prio"] == "C"
    # 有模型分的页不用 h 定档（模型说了算）
    scores = {(2, 1, ""): {"q": 0.1, "head": "foreign", "basis": "bbox"}}
    rows = {(r["col"], r["slot"]): r for r in M.page_rows(7, rs, scores, decide, set(), 0.9, 0.95, heur, 0.7)}
    assert rows[(2, 1)]["prio"] == "C" and rows[(2, 1)]["h"] == 0.8
