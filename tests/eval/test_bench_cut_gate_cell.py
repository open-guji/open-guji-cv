"""cut-gate-cell：冻结的字框＋原图直接过出口闸的格级检测（不重跑切分）。自己造一页两个字，不依赖真书数据。"""
import hashlib
import json

import cv2
import numpy as np

from open_guji_cv.eval import bench as B
from open_guji_cv.eval.benches import cut_gate_cell as G

W, H = 400, 700


def _page():
    """一列两个字（实心块里留白当笔画）：上字 y 100–220，下字 y 260–380。"""
    g = np.full((H, W), 255, np.uint8)
    for y0 in (100, 260, 420):
        for k in range(4):
            g[y0 + k * 30:y0 + k * 30 + 14, 150:250] = 0
        g[y0:y0 + 104, 195:207] = 0
    return g


def _tr(x0, y0, x1, y1):                               # 左上原点 → 产物坐标（右上原点）
    return [W - x1, y0, W - x0, y1]


def _gold(tmp_path, sha):
    gold = tmp_path / "gold"
    (gold / "pages").mkdir(parents=True)
    # 第 1 格框对；第 2 格的框往上多罩了第 1 格的下半截（带进邻字）；第 3 格框对
    boxes = {1: (148, 98, 252, 206), 2: (148, 160, 252, 366), 3: (148, 418, 252, 526)}
    rec = {"vol": "01", "page": 3, "page_sha256": sha, "img_wh": [W, H], "src": "test",
           "columns": [{"col": 1, "period": 160.0,
                        "cells": [{"slot": s, "sub": None, "bbox_page": _tr(*b)} for s, b in boxes.items()]}]}
    (gold / "pages" / "01.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    (gold / "bench.json").write_text(json.dumps({"book": "bk", "vols": {"01": {"pages": [3]}}}), encoding="utf-8")
    labs = [{"key": f"t:01:3:1:{s}", "vol": "01", "page": 3, "col": 1, "slot": s, "sub": None, "box": list(boxes[s]),
             "label": lab, "tier": "human", "split": "eval", "kinds": kinds}
            for s, lab, kinds in ((1, "ok", []), (2, "bad", ["foreign"]), (3, "ok", []))]
    (gold / "labels.jsonl").write_text("".join(json.dumps(x) + "\n" for x in labs), encoding="utf-8")
    return gold


def _ctx(tmp_path, gold, params=None):
    # 2026-12-09 起 cut_gate 缺省开 cellq_v2＋seam_mask：本文件测规则闸，cell_quality 关掉
    params = {"cut_gate": {"cell_quality": "", **((params or {}).get("cut_gate") or {})}}
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True, exist_ok=True)
    (books / "01.yaml").write_text("id: '01'\nraw_dir: raw/01\n", encoding="utf-8")
    return B.BenchCtx("bk", ["01"], tmp_path / "w", {"gold": str(gold), "ws": str(tmp_path / "ws"), "data": str(tmp_path / "data")},
                      params=params)


def test_gate_cell_flags_bad_box_not_good_ones(tmp_path, monkeypatch):
    from open_guji_cv.gates import cut_gate as CG
    raw = tmp_path / "ws" / "raw" / "01"
    raw.mkdir(parents=True)
    cv2.imwrite(str(raw / "3.png"), _page())
    gold = _gold(tmp_path, hashlib.sha256((raw / "3.png").read_bytes()).hexdigest())
    assert G.plan(gold, "bk", []) == {"01": [3]} and G.plan(gold, "bk", ["02"]) == {}
    monkeypatch.setattr(CG, "SEAM_MASK", False)
    ctx = _ctx(tmp_path, gold)
    r = G.gate_cell_score(ctx, G.gate_cell_run(ctx))
    m = r.metrics
    assert (m["bad"], m["ok"], m["hit"], m["false"], m["missing"]) == (1, 2, 1, 0, 0)
    assert m["recall"] == 1.0 and m["false_alarm"] == 0.0 and m["precision"] == 1.0
    assert m["by_signal"]["cell_foreign_ink"]["hit"] == 1 and m["by_kind"]["foreign"]["recall"] == 1.0
    assert m["by_tier"]["human"]["rule"]["hit"] == 1 and m["by_head"] is None        # 书没开模型：只有规则旗
    assert {x["id"]: x["ok"] for x in r.items} == {"t:01:3:1:1": True, "t:01:3:1:2": True, "t:01:3:1:3": True}
    # 规则关掉（常量 FOREIGN_INK=False）→ 坏格报不出来，逐格 ok 翻成 False
    monkeypatch.setattr(CG, "FOREIGN_INK", False)
    ctx2 = _ctx(tmp_path, gold)
    ctx2.work = tmp_path / "w2"
    m2 = G.gate_cell_score(ctx2, G.gate_cell_run(ctx2))
    assert m2.metrics["recall"] == 0.0 and [x["ok"] for x in m2.items if x["label"] == "bad"] == [False]


def test_gate_cell_seam_mask_uses_frozen_seam(tmp_path, monkeypatch):
    """冻结的折线（游程写法）＋ `SEAM_MASK`：第 2 格的缝把带进来的上字下半截抹掉后，规则不再报它。"""
    from open_guji_cv.gates import cut_gate as CG
    raw = tmp_path / "ws" / "raw" / "01"
    raw.mkdir(parents=True)
    cv2.imwrite(str(raw / "3.png"), _page())
    gold = _gold(tmp_path, hashlib.sha256((raw / "3.png").read_bytes()).hexdigest())
    f = gold / "pages" / "01.jsonl"
    rec = json.loads(f.read_text(encoding="utf-8"))
    c2 = rec["columns"][0]["cells"][1]
    # 列图坐标取成与页图左上原点一致（bbox_col＝左上框、x0＝0）：缝在 y=240（上字底 204 之下、下字顶 260 之上）
    c2.update(bbox_col=[148.0, 160.0, 252.0, 366.0], x0=0.0, seam_top={"n": W, "runs": [[0, 240]]}, seam_bottom=None)
    f.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    monkeypatch.setattr(CG, "SEAM_MASK", True)
    ctx = _ctx(tmp_path, gold)
    r = G.gate_cell_score(ctx, G.gate_cell_run(ctx))
    assert r.metrics["seam_mask"] == {"01": True}
    assert [x["flag"] for x in r.items if x["label"] == "bad"] == [False]      # 抹掉以后字块干净：不报
    monkeypatch.setattr(CG, "SEAM_MASK", False)
    ctx0 = _ctx(tmp_path, gold)
    ctx0.work = tmp_path / "w0"
    assert [x["flag"] for x in G.gate_cell_score(ctx0, G.gate_cell_run(ctx0)).items if x["label"] == "bad"] == [True]


def test_gate_cell_page_sha_mismatch_is_missing(tmp_path):
    raw = tmp_path / "ws" / "raw" / "01"
    raw.mkdir(parents=True)
    cv2.imwrite(str(raw / "3.png"), _page())
    gold = _gold(tmp_path, "0" * 64)                   # 冻结时的页图不是这一张
    ctx = _ctx(tmp_path, gold)
    r = G.gate_cell_score(ctx, G.gate_cell_run(ctx))
    assert r.metrics["missing"] == 3 and r.metrics["recall"] is None and r.n == 3
    assert ctx.env["gate_cell"]["missing_pages"][0]["why"] == "页图 sha 与冻结时不同"
    r = B.trust_check(B.get("cut-gate-cell"), r)        # 缺样本率超限：可信门判 failed，不当通过
    assert r.status == "failed" and not r.trust["ok"]


def test_prf_counts():
    it = [{"label": "bad", "flag": True}, {"label": "bad", "flag": False}, {"label": "ok", "flag": True}, {"label": "ok", "flag": False}]
    assert G.prf(it) == {"bad": 2, "ok": 2, "hit": 1, "false": 1, "recall": 0.5, "false_alarm": 0.5, "precision": 0.5}
    assert G.prf([])["recall"] is None and G.prf([])["precision"] is None


def test_gate_cell_char_like_reported_apart(tmp_path):
    """「并或劈后像单字」的坏格（kinds 带 char_like）：主指标照数，另报不含这类的 recall_visible，by_kind 单列；
    金标 bench.json 的 char_like 记这本书看过没有。"""
    raw = tmp_path / "ws" / "raw" / "01"
    raw.mkdir(parents=True)
    cv2.imwrite(str(raw / "3.png"), _page())
    gold = _gold(tmp_path, hashlib.sha256((raw / "3.png").read_bytes()).hexdigest())
    ctx = _ctx(tmp_path, gold)
    m = G.gate_cell_score(ctx, G.gate_cell_run(ctx)).metrics
    assert m["recall_visible"] == 1.0 and m["visible"] == {"bad": 1, "hit": 1} and m["char_like_reviewed"] is False
    # 第 3 格（框是对的，检测不会报）改标成「像单字」的坏格：主指标 1/2，不含这类 1/1
    labs = [json.loads(l) for l in (gold / "labels.jsonl").read_text(encoding="utf-8").splitlines()]
    labs[2].update(label="bad", kinds=["merge", G.CHAR_LIKE])
    (gold / "labels.jsonl").write_text("".join(json.dumps(x) + "\n" for x in labs), encoding="utf-8")
    b = json.loads((gold / "bench.json").read_text(encoding="utf-8"))
    (gold / "bench.json").write_text(json.dumps({**b, "char_like": "reviewed"}), encoding="utf-8")
    ctx2 = _ctx(tmp_path, gold)
    ctx2.work = tmp_path / "w2"
    m2 = G.gate_cell_score(ctx2, G.gate_cell_run(ctx2)).metrics
    assert (m2["bad"], m2["hit"], m2["recall"]) == (2, 1, 0.5)
    assert m2["recall_visible"] == 1.0 and m2["visible"] == {"bad": 1, "hit": 1} and m2["char_like_reviewed"] is True
    assert m2["by_kind"][G.CHAR_LIKE] == {**m2["by_kind"][G.CHAR_LIKE], "bad": 1, "hit": 0, "recall": 0.0}
