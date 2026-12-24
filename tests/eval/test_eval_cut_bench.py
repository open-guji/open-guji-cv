"""切字 benchmark 打分（`eval/cut_bench`、`eval/cut_frame`、`eval/cut_ink`）：自造金标与产物，只验打分口径。"""
from __future__ import annotations

import json

import numpy as np
import pytest

from open_guji_cv.eval import cut_bench, cut_frame, cut_ink


def _quad(x0, y0, x1, y1):
    return [[x1, y0], [x0, y0], [x0, y1], [x1, y1]]


def _bench(tmp_path, n_cols=4):
    """一册一页、n_cols 列、每列 3 格（格高 100）；第 1 列预测少一格（坏列），其余全对。"""
    b = tmp_path / "bench" / "bk"
    (b / "gold").mkdir(parents=True)
    (b / "bench.json").write_text(json.dumps({"book": "bk", "vols": {"01": {"pages": [5]}},
                                              "splits": {"random": {"01": [5]}}}))
    pred_cols = []
    with open(b / "gold" / "01-0005.jsonl", "w") as fh:
        for c in range(1, n_cols + 1):
            cells = [{"slot": s, "sub": None, "kind": "char", "quad": _quad(100 * c, 100 * s, 100 * c + 80, 100 * s + 100)}
                     for s in range(1, 4)]
            fh.write(json.dumps({"id": f"5:{c}", "vol": "01", "page": 5, "col": c, "label_origin": "human",
                                 "status": "active", "n": 3, "kinds": ["char"] * 3, "cells": cells}) + "\n")
            pc = [{"slot": x["slot"], "kind": "char", "quad_page": x["quad"]} for x in cells]
            pred_cols.append({"col": c, "cells": pc[:2] if c == 1 else pc})
    prod = tmp_path / "run" / "ws" / "products" / "01"
    (prod / "row_segment").mkdir(parents=True)
    (prod / "row_segment" / "p0005.json").write_text(json.dumps({"cells": {"page": 5, "columns": pred_cols}}))
    return b, prod


def test_score_dir_counts_and_sets(tmp_path):
    b, prod = _bench(tmp_path)
    r = cut_bench.score_dir(b, prod.parent)
    assert r["columns"] == 4 and r["L2_col_exact"] == 3 and r["L1_count_ok"] == 3
    assert r["by_set"]["random"]["columns"] == 4
    assert r["cols"]["01:5:1"]["exact"] is False


def test_alt_cover(tmp_path):
    """A 层候选覆盖：坏列 1 的备选里有一份全对（covered）；好列 2 多出一份错的备选（风险面）；来源从旗或 origin 字段认。"""
    b, prod = _bench(tmp_path)
    f = prod / "row_segment" / "p0005.json"
    d = json.loads(f.read_text())
    good = d["cells"]["columns"][1]["cells"]
    col1 = [dict(c, quad_page=_quad(100, 100 * c["slot"], 180, 100 * c["slot"] + 100)) for c in good]
    d["cells"]["alt_columns"] = [
        {"col": 1, "cells": col1[:1], "flags": ["alt_cut：不带先验的备选格网"]},            # 错的一份
        {"col": 1, "cells": col1, "origin": "n+1", "alt_id": "a2"},                         # 对的一份
        {"col": 2, "cells": good[:2], "flags": ["alt_nojz：…"]}]                            # 好列上的错备选
    f.write_text(json.dumps(d))
    r = cut_bench.alt_cover(b, prod.parent)
    assert (r["wrong"], r["wrong_with_alt"], r["covered"], r["cover"]) == (1, 1, 1, 1.0)
    assert (r["good"], r["good_with_alt"], r["alts_on_good"], r["alts_on_good_exact"]) == (3, 1, 1, 0)
    assert r["by_origin"]["n+1"] == {"alts": 1, "on_wrong": 1, "hit_wrong": 1, "on_good": 0}
    assert r["by_origin"]["alt_cut"]["hit_wrong"] == 0 and r["by_origin"]["alt_nojz"]["on_good"] == 1
    assert r["oracle_col_exact"] == 1.0 and r["cand_ratio"] == 1.75
    assert r["cols"]["01:5:1"]["hit"] == ["n+1"]
    # 统一接口：逐列 ok＝主切法或备选里有一份全对
    from open_guji_cv.eval.benches import cut_parts
    work = tmp_path / "work" / "bench"
    work.mkdir(parents=True)
    (work / "bk").symlink_to(b)
    br = cut_parts._alt_cover_score(_ctx(tmp_path, b), tmp_path / "run")
    assert br.metrics["cover"] == 1.0 and all(x["ok"] for x in br.items)


def test_gate_metrics_recall_and_false_alarm(tmp_path):
    b, prod = _bench(tmp_path)
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [
        {"col": 1, "admitted": False, "reject": ["L1c 列宽"], "flags": []},    # 坏列被拦：检出
        {"col": 2, "admitted": True, "reject": [], "flags": ["L2b 噪点"]},      # 好列被打旗：误报（只算 any 档）
        {"col": 3, "admitted": True, "reject": [], "flags": []},
        {"col": 4, "admitted": True, "reject": [], "flags": []}]}
    rg = {"page": 5, "admitted": True, "columns": [{"col": 4, "admitted": True, "flags": [], "sliver_slots": [2]}]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm, "row_segment_gate_manifest": rg}))
    r = cut_bench.gate_metrics(b, prod.parent)
    assert (r["bad"], r["good"]) == (1, 3)
    assert r["tiers"]["block"]["recall"] == 1.0 and r["tiers"]["block"]["false_alarm_rate"] == 0.0
    assert r["tiers"]["any"]["hit_good"] == 2                       # 列 2 旗、列 4 碎格
    assert {x["col"] for x in r["false_alarm"]} == {"01:5:2", "01:5:4"}


def test_gate_metrics_suspect_tier_ignores_info_flags(tmp_path):
    """suspect 档：只带说明性旗（粘连、可改善）的列不算被闸怀疑；any 档照旧算。"""
    b, prod = _bench(tmp_path)
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [{"col": c, "admitted": True, "reject": [], "flags": []} for c in (1, 2, 3, 4)]}
    rg = {"page": 5, "admitted": True, "columns": [
        {"col": 1, "admitted": True, "flags": ["cut_touching：2 条格线真粘连（R2s），图像极限，flag 不算错",
                                               "cell_foreign_ink：slot 4（0.15） 字框里带进上下邻字的墨（flag 不算错）"]},
        {"col": 2, "admitted": True, "flags": ["cut_touching：1 条格线真粘连（R2s），图像极限，flag 不算错"]},
        {"col": 3, "admitted": True, "flags": ["cut_improvable：1 条格线可改善（R2），未修"]},
        {"col": 4, "admitted": True, "flags": []}]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm, "row_segment_gate_manifest": rg}))
    r = cut_bench.gate_metrics(b, prod.parent)
    assert (r["bad"], r["good"]) == (1, 3)
    assert r["tiers"]["any"]["hit_bad"] == 1 and r["tiers"]["any"]["hit_good"] == 2
    assert r["tiers"]["suspect"]["hit_bad"] == 1 and r["tiers"]["suspect"]["hit_good"] == 0
    assert r["tiers"]["suspect"]["precision"] == 1.0
    assert [r["cols"][f"01:5:{c}"]["suspect"] for c in (1, 2, 3, 4)] == [True, False, False, False]


def test_gate_metrics_final_truth(tmp_path):
    """真值按最终产物：cell_shrink 判空的格不算字——金标没有的被清掉＝对，金标是字被清掉＝丢字记坏；旧口径留在 rs。"""
    b, prod = _bench(tmp_path)
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [{"col": c, "admitted": True, "reject": [], "flags": []} for c in (1, 2, 3, 4)]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm}))
    rs = json.loads((prod / "row_segment" / "p0005.json").read_text())
    cols = {c["col"]: c for c in rs["cells"]["columns"]}
    base = cut_bench.gate_metrics(b, prod.parent)
    assert base["scoring"] == "final" and base["rs"]["bad"] == base["bad"] and base["dropped"] == base["junk_ok"] == []
    good = next(int(k.rsplit(":", 1)[1]) for k, v in base["cols"].items() if not v["bad"])
    # ① 好列：最终步把一个金标里的字清空 → 丢字，新口径坏、旧口径好
    cell = next(c for c in cols[good]["cells"] if c.get("kind") not in ("blank", None))
    (prod / "cell_shrink").mkdir()
    ci = {"char_index": {"page": 5, "columns": [{"chars": [
        {"id": f"01:5:{good}:{cell['slot']}", "slot": cell["slot"], "sub": cell.get("sub"), "cell_type": "empty"}]}]}}
    (prod / "cell_shrink" / "p0005.json").write_text(json.dumps(ci))
    r = cut_bench.gate_metrics(b, prod.parent)
    assert r["dropped"] == [f"01:5:{good}"] and r["bad"] == base["bad"] + 1 and r["rs"]["bad"] == base["bad"]
    # ② 好列：row_segment 多出一格（金标没有），最终步清掉 → 旧口径坏、新口径好
    junk = dict(cell, slot=99, quad_page=[[p[0], p[1] + 5000] for p in cell["quad_page"]])
    cols[good]["cells"].append(junk)
    (prod / "row_segment" / "p0005.json").write_text(json.dumps(rs))
    ci["char_index"]["columns"][0]["chars"] = [{"id": f"01:5:{good}:99", "slot": 99, "sub": junk.get("sub"), "cell_type": "empty"}]
    (prod / "cell_shrink" / "p0005.json").write_text(json.dumps(ci))
    r = cut_bench.gate_metrics(b, prod.parent)
    assert r["junk_ok"] == [f"01:5:{good}"] and r["bad"] == base["bad"] and r["rs"]["bad"] == base["bad"] + 1
    assert cut_bench.gate_metrics(b, prod.parent, final=False)["bad"] == base["bad"] + 1


def test_gate_metrics_skips_pages_without_gate(tmp_path):
    b, prod = _bench(tmp_path)
    r = cut_bench.gate_metrics(b, prod.parent)
    assert r["columns"] == 0 and r["pages_no_gate"] == ["01:5"]


def test_cut_frame_judge_and_flips():
    gold = [10, 10, 50, 60]
    assert cut_frame.judge([10, 10, 50, 60], gold, 2)["iou_ok"]
    j = cut_frame.judge([10, 15, 50, 60], gold, 2)        # 上边往里收 5px：切笔
    assert j["cut"] and not j["junk"]
    j = cut_frame.judge([5, 10, 50, 60], gold, 2)         # 左边往外扩 5px：带渣
    assert j["junk"] and not j["cut"]
    assert cut_frame.judge(None, gold, 2)["missing"]
    items = [{"key": "k1", "book": "bk", "vol": "01", "page": 1, "col": 1, "slot": 2, "sub": None,
              "tight": gold, "status": "ok", "split": "tune", "tags": []}]
    a = cut_frame.score(items, {("01", 1, 1, 2, None): [10, 10, 50, 60]})
    b = cut_frame.score(items, {("01", 1, 1, 2, None): [10, 15, 50, 60]})
    assert a["groups"]["all"]["cut"] == 0 and b["groups"]["all"]["cut"] == 1
    fl = cut_frame.flips(a, b)
    assert len(fl) == 1 and fl[0]["worse"]


def test_clean_ink_box():
    W, H = 200, 300
    ink = np.zeros((H, W), bool)
    ink[120:170, 60:90] = True                            # 格内一笔：干净
    quad = _quad(W - 120, 100, W - 40, 200)                # 页坐标（x 从右量）：图像 x 40–120
    box, why = cut_ink.clean_ink_box(ink, W, quad)
    assert why == "ok" and box == [W - 1 - 90.0, 120.0, W - 1 - 60.0, 170.0]   # 右上坐标按产物口径 W−1−x
    ink[190:230, 70:75] = True                            # 跨下格界：不干净
    assert cut_ink.clean_ink_box(ink, W, quad) == (None, "跨格界")


# ---------------------------------------------------------------- bench 统一接口（eval/benches/cut_parts.py）
def _ctx(tmp_path, gold):
    from open_guji_cv.eval.bench import BenchCtx
    return BenchCtx("bk", ["01"], tmp_path / "work", {"gold": str(gold)})


def test_bench_cut_gate_items(tmp_path):
    from open_guji_cv.eval.benches import cut_parts
    b, prod = _bench(tmp_path)
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [
        {"col": 1, "admitted": False, "reject": ["L1c 列宽"], "flags": []},
        {"col": 2, "admitted": True, "reject": [], "flags": ["L2b 噪点"]},
        {"col": 3, "admitted": True, "reject": [], "flags": []},
        {"col": 4, "admitted": True, "reject": [], "flags": []}]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm, "row_segment_gate_manifest": {"columns": []}}))
    work = tmp_path / "work" / "bench"
    work.mkdir(parents=True)
    (work / "bk").symlink_to(b)
    r = cut_parts._gate_score(_ctx(tmp_path, b), tmp_path / "run")
    assert r.metrics["any_recall"] == 1.0 and r.metrics["block_recall"] == 1.0
    assert r.metrics["suspect_recall"] == 1.0 and all("suspect" in x for x in r.items)
    assert r.metrics["scoring"] == "final" and r.metrics["any_recall_rs"] == 1.0 and r.metrics["dropped_cols"] == 0
    assert {x["id"]: x["ok"] for x in r.items} == {"01:5:1": True, "01:5:2": False, "01:5:3": True, "01:5:4": True}


def test_bench_cut_frame_shard(tmp_path):
    from open_guji_cv.eval.benches import cut_parts
    gold = tmp_path / "ds" / "char-segmentation" / "cut-bench" / "bk"
    gold.mkdir(parents=True)
    sh = tmp_path / "ds" / "char-segmentation" / "shrink-ink"
    sh.mkdir()
    rows = [{"key": "k1", "book": "bk", "vol": "01", "page": 5, "col": 1, "slot": 1, "sub": None, "tight": [10, 10, 50, 60]},
            {"key": "k2", "book": "bk", "vol": "01", "page": 5, "col": 1, "slot": 2, "sub": None, "tight": [10, 110, 50, 160]},
            {"key": "x", "book": "other", "vol": "01", "page": 5, "col": 1, "slot": 3, "sub": None, "tight": [0, 0, 1, 1]}]
    sh.joinpath("items.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    assert cut_parts._P_INK(gold, "bk", []) == {"01": [5]}                   # 只挑这本书
    prod = tmp_path / "run" / "ws" / "products" / "01" / "cell_shrink"
    prod.mkdir(parents=True)
    chars = [{"slot": 1, "bbox_page": [10, 10, 50, 60]}, {"slot": 2, "bbox_page": [10, 118, 50, 160]}]   # 第 2 格上边收 8px：切笔
    prod.joinpath("p0005.json").write_text(json.dumps({"char_index": {"page": 5, "columns": [{"col": 1, "chars": chars}]}}))
    r = cut_parts._frame_score("cut-2e-ink", "shrink-ink", 6.0)(_ctx(tmp_path, gold), tmp_path / "run")
    assert r.n == 2 and r.metrics["cut"] == 1 and r.metrics["iou90"] == 0.5
    assert {x["id"]: x["ok"] for x in r.items} == {"k1": True, "k2": False}


def test_bench_cut_lattice_glue(tmp_path):
    """cut-lattice：打分器取 dataset `cut-lattice/score.py`（这里放一个桩），只验挑书、挑 split、指标与逐列翻转键。"""
    from open_guji_cv.eval.benches import cut_parts
    ds = tmp_path / "ds"
    gold = ds / "char-segmentation" / "cut-bench" / "bk"
    gold.mkdir(parents=True)
    lat = ds / "cut-lattice"
    lat.mkdir()
    rows = [{"key": "bk:01:5:1", "book": "bk", "vol": "01", "page": 5, "col": 1, "group": "wrong", "split": "tune"},
            {"key": "bk:01:7:2", "book": "bk", "vol": "01", "page": 7, "col": 2, "group": "good", "split": "blind"},
            {"key": "x:01:9:1", "book": "x", "vol": "01", "page": 9, "col": 1, "group": "good", "split": "tune"}]
    lat.joinpath("items.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    lat.joinpath("score.py").write_text(
        "def _polys():\n    return {}\n"
        "def run(items, pred, books, split, actual=None):\n"
        "    return {it['key']: {'line_exact': it['group'] == 'wrong', 'ok': 3, 'lines': 4, 'extra': 0, 'count_ok': True,\n"
        "            'n_pred': 5, 'group': it['group'], 'split': it['split']} for it in items if it['book'] in books}\n"
        "def summary(res):\n"
        "    n = len(res); ex = sum(r['line_exact'] for r in res.values())\n"
        "    w = sum(r['group'] == 'wrong' for r in res.values())\n"
        "    return {'all': dict(cols=n, line_exact=ex, count_ok=n, lines=4 * n, lines_ok=3 * n, wrong_cols=w,\n"
        "            wrong_fixed=ex, good_cols=n - w, good_kept=0)}\n")
    assert cut_parts._plan_lattice(gold, "bk", []) == {"01": [5, 7]}          # 冻结按 tune＋blind 全部页
    ctx = _ctx(tmp_path, gold)
    ctx.res["dataset"] = str(ds)
    with pytest.raises(RuntimeError, match="没有 row_segment 产物"):           # 切字没跑全不出数
        cut_parts._lattice_score(ctx, tmp_path / "run")
    for pg in (5, 7):
        f = tmp_path / "run" / "ws" / "products" / "01" / "row_segment" / f"p{pg:04d}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("{}")
    r = cut_parts._lattice_score(ctx, tmp_path / "run")                       # 缺省只量 tune
    assert r.n == 1 and r.metrics["split"] == "tune" and r.metrics["lines_ok"] == 0.75
    assert [x["id"] for x in r.items] == ["bk:01:5:1"] and r.items[0]["ok"] is True
    ctx.args = {"split": "all"}
    r = cut_parts._lattice_score(ctx, tmp_path / "run")
    assert r.n == 2 and r.metrics["good_lost"] == 1


def test_bench_cut_vol_agree():
    from open_guji_cv.eval.benches.cut_vol import col_agree
    a = [(0, 0, 80, 100), (0, 100, 80, 200)]
    assert col_agree(a, [(1, 2, 80, 101), (0, 99, 82, 200)])            # 4px 内算一致
    assert not col_agree(a, [(0, 0, 80, 100), (0, 110, 80, 200)])        # 一格差 10px
    assert not col_agree(a, a[:1])                                       # 格数不同


def _one_col(tmp_path, gold_cells, kinds, pred_cells):
    b = tmp_path / "bench" / "bk"
    (b / "gold").mkdir(parents=True)
    (b / "bench.json").write_text(json.dumps({"book": "bk", "vols": {"01": {"pages": [5]}}}))
    (b / "gold" / "01-0005.jsonl").write_text(json.dumps(
        {"id": "5:1", "vol": "01", "page": 5, "col": 1, "label_origin": "human", "status": "active",
         "n": len(gold_cells), "kinds": kinds, "cells": gold_cells}) + "\n")
    prod = tmp_path / "run" / "ws" / "products" / "01"
    (prod / "row_segment").mkdir(parents=True)
    (prod / "row_segment" / "p0005.json").write_text(json.dumps({"cells": {"page": 5, "columns": [{"col": 1, "cells": pred_cells}]}}))
    return cut_bench.score_dir(b, prod.parent)["cols"]["01:5:1"]


def test_col_exact_ignores_x(tmp_path):
    """新口径：金标 x 按字收窄（列宽 0.6），y 对上就算列全对；旧严口径记错，x 另报。"""
    g = [{"slot": s, "kind": "char", "quad": _quad(140, 100 * s, 260, 100 * s + 100)} for s in (1, 2)]
    p = [{"slot": s, "kind": "char", "quad_page": _quad(100, 100 * s, 300, 100 * s + 100)} for s in (1, 2)]
    c = _one_col(tmp_path, g, ["char", "char"], p)
    assert c["exact"] is True and c["exact_strict"] is False


def test_col_exact_half_cells_coarse(tmp_path):
    """雙行小注半宽格：线偏 20px（字高 100 的 0.25 以内）算对；整格偏 40px 照算错；整格吞半格算错。"""
    g = [{"slot": 1, "kind": "char", "quad": _quad(100, 0, 300, 100)},
         {"slot": 2, "sub": "a", "kind": "jiazhu_a", "quad": _quad(200, 100, 300, 160)},
         {"slot": 2, "sub": "b", "kind": "jiazhu_b", "quad": _quad(100, 100, 200, 160)}]
    kinds = ["char", "jiazhu_a", "jiazhu_b"]
    p = [{"slot": 1, "kind": "char", "quad_page": _quad(100, 0, 300, 100)},
         {"slot": 2, "kind": "jiazhu_a", "quad_page": _quad(200, 100, 300, 140)},
         {"slot": 2, "kind": "jiazhu_b", "quad_page": _quad(100, 100, 200, 180)}]
    c = _one_col(tmp_path, g, kinds, p)
    assert c["exact"] is True and c["exact_strict"] is False
    p[0]["quad_page"] = _quad(100, 40, 300, 100)
    assert _one_col(tmp_path / "x", g, kinds, p)["exact"] is False
    p2 = [p[0] | {"quad_page": _quad(100, 0, 300, 100)}, {"slot": 2, "kind": "char", "quad_page": _quad(100, 100, 300, 160)},
          {"slot": 3, "kind": "char", "quad_page": _quad(100, 160, 300, 260)}]
    assert _one_col(tmp_path / "y", g, kinds, p2)["exact"] is False


def test_score_dir_missing_page_counts_not_crash(tmp_path):
    """缺 row_segment 产物的页不崩（v0.10.9 汉书 p0006 FileNotFoundError）：该页金标列进分母、记错、记缺。"""
    b, prod = _bench(tmp_path)
    (prod / "row_segment" / "p0005.json").unlink()
    r = cut_bench.score_dir(b, prod.parent)
    assert r["pages_missing"] == ["01:5"] and r["missing_cols"] == 4
    assert r["columns"] == 4 and r["L2_col_exact"] == 0
    assert all(c["missing"] for c in r["cols"].values())
    g = cut_bench.gate_metrics(b, prod.parent)
    assert g["missing"] == 4 and g["columns"] == 0


def test_score_dir_skips_frozen_only_pages(tmp_path):
    b, prod = _bench(tmp_path)
    meta = json.loads((b / "bench.json").read_text())
    meta["vols"]["01"]["pages"].append(9)                   # 只冻结、不计分：没有金标、也没有产物，不许崩、不进分母
    meta["frozen_only"] = {"01": [9]}
    (b / "bench.json").write_text(json.dumps(meta))
    r = cut_bench.score_dir(b, prod.parent)
    assert r["columns"] == 4 and r["pages_missing"] == []
def test_check_products_records_missing_pages(tmp_path):
    """切字跑完缺页缺步：记缺哪步哪页＋日志头几条失败原因进 env（只记不判，判归可信门）。"""
    from types import SimpleNamespace

    from open_guji_cv.eval.benches import cut as C
    root = tmp_path / "ws" / "products" / "26"
    for st, pages in (("row_segment", [10]), ("cell_shrink", [10])):
        (root / st).mkdir(parents=True)
        for p in pages:
            (root / st / f"p{p:04d}.json").write_text("{}")
    ctx = SimpleNamespace(env={}, work=tmp_path)
    log = "row_segment p6: 失败 TypeError: header_cols() got an unexpected keyword argument 'anchor'\n完成：row_segment ok 1 / 跳过 0 / 失败 1\n"
    C.check_products(ctx, tmp_path, "26", [6, 10], log)
    m = ctx.env["cut_missing"]["26"]
    assert m["row_segment"] == [6] and m["cell_shrink"] == [6]
    assert m["errors"] == ["row_segment p6: 失败 TypeError: header_cols() got an unexpected keyword argument 'anchor'"]
    ctx2 = SimpleNamespace(env={}, work=tmp_path)
    C.check_products(ctx2, tmp_path, "26", [10], log)
    assert "cut_missing" not in ctx2.env


def test_iou_benches_have_floor_guard():
    """iou 类 bench 有绝对下限（v0.10.9 护栏：汉书 iou90 0.0 没门槛仍判 ok）。"""
    from open_guji_cv.eval import bench as B
    for bid, floor in (("cut-2e-frame", 0.6), ("cut-2e-ink", 0.8)):
        spec = B.get(bid)
        g = [x for x in spec.guards if x.metric == "iou90"]
        assert g and g[0].dir == "min" and g[0].limit == floor
        r = B.apply_guards(spec, B.BenchResult(bid, "bk", ["1"], {"iou90": 0.0, "missing": 0}, "iou90", n=10))
        assert r.status == "regressed"


def test_denoise_params_from_book_config(tmp_path):
    """cut-2e-denoise 的 speck_clean 取这册书的真实配置（不写死开关）：册配置开了就有，没开是 None，--params 可盖。"""
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval.benches import cut_denoise as D
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    (books / "01.yaml").write_text("id: '01'\nraw_dir: raw\nparams:\n  cell_shrink:\n    speck_clean: {area: 0.01}\n", encoding="utf-8")
    (books / "02.yaml").write_text("id: '02'\nraw_dir: raw\n", encoding="utf-8")
    ctx = B.BenchCtx("bk", ["01", "02"], tmp_path / "w", {"data": str(tmp_path / "data")})
    assert D._params(ctx, "01").area == 0.01 and D._params(ctx, "02") is None
    ctx.params = {"speck_clean": {"area": 0.02}}
    assert D._params(ctx, "02").area == 0.02
    ctx.params = {"row_segment": {}}
    with pytest.raises(ValueError):
        D._params(ctx, "01")


def test_pinned_cols_layered_out_of_main(tmp_path):
    """生产里人定切分的列（manual-cells 等）单独分层 by_pinned，不进主指标、闸的检出率与翻转清单（CV0 11-30）。"""
    b, prod = _bench(tmp_path)
    d = tmp_path / "data" / "feedback" / "verdicts" / "char-segmentation"
    (d / "manual-cells").mkdir(parents=True)
    (d / "touching-cuts").mkdir()
    (d / "manual-cells" / "items.jsonl").write_text(
        json.dumps({"anchor": {"book": "01", "page": 5, "col": 1}, "status": "active"}) + "\n"
        + json.dumps({"anchor": {"book": "01", "page": 5, "col": 2}, "status": "stale"}) + "\n")
    (d / "touching-cuts" / "items.jsonl").write_text(
        json.dumps({"anchor": {"book": "01", "page": 5, "col": 1, "slot": 2}, "status": "active"}) + "\n"
        + json.dumps({"anchor": {"book": "09", "page": 5, "col": 3}}) + "\n")
    pins = cut_bench.pinned_cols(tmp_path / "data")
    assert pins == {"01:5:1": ["manual-cells", "touching-cuts"], "09:5:3": ["touching-cuts"]}
    assert cut_bench.pinned_cols(tmp_path / "nowhere") == {}
    r = cut_bench.score_dir(b, prod.parent, pinned=pins)
    assert r["columns"] == 3 and r["L2_col_exact"] == 3            # 坏列（第 1 列）是人钉列，不进主指标
    assert r["by_pinned"] == {"free": {"columns": 3, "L1_count_ok": 3, "L2_col_exact": 3},
                              "pinned": {"columns": 1, "L1_count_ok": 0, "L2_col_exact": 0}}
    assert r["cols"]["01:5:1"]["pinned"] == ["manual-cells", "touching-cuts"] and "pinned" not in r["cols"]["01:5:2"]
    (prod / "cut_gate").mkdir()
    gm = {"page": 5, "admitted": True, "columns": [{"col": c, "admitted": True, "reject": [], "flags": ["x"] if c == 1 else []}
                                                   for c in range(1, 5)]}
    (prod / "cut_gate" / "p0005.json").write_text(json.dumps({"gate_manifest": gm}))
    g = cut_bench.gate_metrics(b, prod.parent, pinned=pins)
    assert (g["columns"], g["bad"], g["good"]) == (3, 0, 3)
    assert g["by_pinned"] == {"columns": 1, "bad": 1, "any_hit_bad": 1, "any_hit_good": 0}
    assert g["cols"]["01:5:1"]["pinned"]
    r0 = cut_bench.score_dir(b, prod.parent)                         # 不给 pinned：同以前
    assert r0["columns"] == 4 and r0["by_pinned"]["pinned"]["columns"] == 0


def test_freeze_page_map_pins_pack_result(tmp_path):
    """冻结时把产物包整册配页的结果钉进 bench：配上的钉半叶、没配上的钉 null，strict 改 loose，重拷 corpus 后能补回。"""
    import json

    from open_guji_cv.eval import cut_bench as CB
    out, pack = tmp_path / "bench", tmp_path / "pack"
    for vol, rows in (("039", [{"page": 77, "head": None, "confident": False}]),
                      ("046", [{"page": 34, "head": "H-34a", "confident": True},
                               {"page": 35, "head": "H-35a", "confident": False},
                               {"page": 36, "head": "H-36a", "confident": True}])):
        (pack / vol / "row_segment").mkdir(parents=True)
        (pack / vol / "row_segment" / "_page_map.json").write_text(json.dumps({"how": "column_text", "rows": rows}))
        (out / "books").mkdir(parents=True, exist_ok=True)
        (out / "books" / f"{vol}.yaml").write_text(
            "params:\n  row_segment:\n    page_map: strict\n    page_map_pins: pins.jsonl\n")
    (out / "corpus").mkdir()
    human = '{"book": "046", "page": 36, "head": "HUMAN"}\n'
    (out / "corpus" / "pins.jsonl").write_text(human)
    assert CB._freeze_page_map(out, pack / "039", "039", [77]) == 1
    (out / "corpus" / "pins.jsonl").write_text(human)          # 下一册冻结会重拷 corpus
    (out / "books" / "039.yaml").write_text(                   # ……也会重拷 books：039 被拷回 strict，要重新改成 loose
        "params:\n  row_segment:\n    page_map: strict\n    page_map_pins: pins.jsonl\n")
    assert CB._freeze_page_map(out, pack / "046", "046", [34, 35, 36, 99]) == 3
    got = {(r["book"], r["page"]): r["head"] for r in map(json.loads, (out / "corpus" / "pins.jsonl").read_text().splitlines())}
    assert got == {("046", 36): "HUMAN", ("039", 77): None, ("046", 34): "H-34a", ("046", 35): None}
    assert "page_map: loose" in (out / "books" / "039.yaml").read_text()
    # 不是逐列参照配页的包：不动
    (pack / "050" / "row_segment").mkdir(parents=True)
    (pack / "050" / "row_segment" / "_page_map.json").write_text(json.dumps({"how": "pins", "rows": []}))
    (out / "books" / "050.yaml").write_text("params:\n  row_segment:\n    page_map: strict\n    page_map_pins: pins.jsonl\n")
    assert CB._freeze_page_map(out, pack / "050", "050", [34]) == 0
    assert "page_map: strict" in (out / "books" / "050.yaml").read_text()


def test_split_frozen_skips_pages_missing_layout(tmp_path):
    """从按步冻结包起跑：包里没有 border_detect 的页、索引 partial_steps 点了 border_detect 的页记跳过，其余照跑；
    没给 frozen_root 时一页不动。分片样本落在跳过页上的不算缺样本。"""
    from types import SimpleNamespace

    from open_guji_cv.eval.benches import cut as C
    from open_guji_cv.eval.benches import cut_parts as P
    root = tmp_path / "frozen"
    (root / "products" / "42" / "border_detect").mkdir(parents=True)
    for p in (5, 6, 7):
        (root / "products" / "42" / "border_detect" / f"p{p:04d}.json").write_text("{}")
    ctx = SimpleNamespace(env={}, vols=["42"],
                          res={"frozen_root": str(root), "frozen_skip": {"42": {"7": ["border_detect"], "6": ["cut_gate"]}}})
    assert C.split_frozen(ctx, "42", [5, 6, 7, 8]) == [5, 6]
    assert ctx.env["skipped_pages"] == {"42": [7, 8]}
    assert C.is_skipped(ctx, "42", 8) and not C.is_skipped(ctx, "42", 5)
    rows = [{"vol": "42", "page": 5, "id": "a"}, {"vol": "42", "page": 8, "id": "b"}]
    assert [r["id"] for r in P.gold_rows(ctx, rows)] == ["a"]
    plain = SimpleNamespace(env={}, res={})
    assert C.split_frozen(plain, "42", [5, 8]) == [5, 8] and "skipped_pages" not in plain.env


def test_freeze_takes_layout_from_frozen_pack(tmp_path):
    """`freeze --layout-from`：第一步产物从冻结包取，参照用的第二步产物仍从产物包取。"""
    from argparse import Namespace

    import cv2

    from open_guji_cv.eval import cut_bench as CB
    ws, data, pack, fr, gold = (tmp_path / n for n in ("ws", "data", "pack", "frozen", "gold"))
    (ws / "raw" / "01").mkdir(parents=True)
    (ws / "workspace.yaml").write_text("id: x\n")
    cv2.imwrite(str(ws / "raw" / "01" / "5.png"), np.zeros((4, 4), np.uint8))
    (data / "books").mkdir(parents=True)
    (data / "books" / "01.yaml").write_text("raw_dir: raw/01\n")
    for root, st, body in ((pack, "border_detect", '{"from": "pack"}'), (fr, "border_detect", '{"from": "frozen"}'),
                           (pack, "row_segment", '{"from": "pack"}')):
        (root / "01" / st).mkdir(parents=True)
        (root / "01" / st / "p0005.json").write_text(body)
    gold.mkdir()
    (gold / "01-0005.jsonl").write_text("")
    CB.freeze(Namespace(ws=str(ws), data=str(data), pack=str(pack), book="bk", vol="01", pages="5", out=str(tmp_path / "out"),
                        gold_from=str(gold), overwrite=False, layout_from=str(fr)))
    out = tmp_path / "out" / "bk"
    assert json.loads((out / "products" / "01" / "border_detect" / "p0005.json").read_text()) == {"from": "frozen"}
    assert json.loads((out / "ref_products" / "01" / "row_segment" / "p0005.json").read_text()) == {"from": "pack"}


# ---------------------------------------------------------------- cut-2a-perturb（eval/benches/cut_perturb.py）
def test_perturb_borders_deterministic_and_bounded(tmp_path):
    """扰动臂：v<d> 每条竖线各自 ±d、vs<d> 同向 +d、hs<d> 版框上下各缩 d；同一种子同一页结果相同，line_index 不动。"""
    import random
    from open_guji_cv.eval.benches import cut_perturb as P
    def page():
        v = [{"x_at_top": 100.0 * i, "slope": 0.0} for i in range(9)]
        return {"borders": {"verticals": [dict(x) for x in v], "verticals_straight": [dict(x) for x in v],
                            "top": {"y_at_right": 50.0}, "bottom": {"y_at_right": 2500.0}},
                "line_index": {"lines": [{"x0": 1.0}]}}
    a = P.perturb_borders(page(), "v2", random.Random(7))
    b = P.perturb_borders(page(), "v2", random.Random(7))
    assert a == b
    d = [x["x_at_top"] - 100.0 * i for i, x in enumerate(a["borders"]["verticals"])]
    assert all(abs(x) <= 2 and x == int(x) for x in d) and any(d)
    assert [x["x_at_top"] for x in a["borders"]["verticals"]] == [x["x_at_top"] for x in a["borders"]["verticals_straight"]]
    assert a["line_index"] == page()["line_index"] and a["borders"]["top"]["y_at_right"] == 50.0
    s = P.perturb_borders(page(), "vs3", random.Random(1))
    assert all(x["x_at_top"] == 100.0 * i + 3 for i, x in enumerate(s["borders"]["verticals"]))
    h = P.perturb_borders(page(), "hs2", random.Random(1))
    assert (h["borders"]["top"]["y_at_right"], h["borders"]["bottom"]["y_at_right"]) == (52.0, 2498.0)
    with pytest.raises(ValueError):
        P.parse_arm("x1")
    d_ = tmp_path / "products" / "01" / "border_detect"
    d_.mkdir(parents=True)
    (d_ / "p0005.json").write_text(json.dumps(page()))
    assert P.perturb_products(tmp_path / "products", "v1", 1130) == 1
    one = json.loads((d_ / "p0005.json").read_text())
    (d_ / "p0005.json").write_text(json.dumps(page()))
    P.perturb_products(tmp_path / "products", "v1", 1130)
    assert json.loads((d_ / "p0005.json").read_text()) == one


def test_perturb_compare_and_summarize(tmp_path):
    """一臂对基线：第 2 列由对变错（少一格）、第 3 列线挪 20px（列全对的容差内，仍对，但算动了）、第 1 列基线就错；keep 只在基线全对的列里算。"""
    from open_guji_cv.eval.benches import cut_perturb as P
    b, prod = _bench(tmp_path)
    arm = tmp_path / "arm" / "ws" / "products" / "01" / "row_segment"
    arm.mkdir(parents=True)
    d = json.loads((prod / "row_segment" / "p0005.json").read_text())
    cols = d["cells"]["columns"]
    cols[1]["cells"] = cols[1]["cells"][:2]
    for c in cols[2]["cells"][1:2]:
        c["quad_page"] = _quad(300, 220, 380, 300)
    (arm / "p0005.json").write_text(json.dumps(d))
    for root, per in ((prod, 120.0), (arm.parent, 118.5)):
        (root / "column_geometry").mkdir()
        (root / "column_geometry" / "p0005.json").write_text(json.dumps({"column_geometry": {"period": per}}))
    r = P.compare(cut_bench, b, prod.parent, arm.parents[1])
    c = r["cols"]
    assert (c["01:5:1"]["base_ok"], c["01:5:2"]["base_ok"], c["01:5:2"]["ok"]) == (False, True, False)
    assert c["01:5:2"]["count_changed"] and c["01:5:3"]["moved"] and c["01:5:3"]["max_dy"] == 20.0
    assert not c["01:5:4"]["moved"] and (r["period_changed"], r["period_max_d"]) == (1, 1.5)
    m = P.summarize({"v1": r, "hs2": r})
    assert m["arms"]["v1"]["worse_list"] == ["01:5:2"] and m["arms"]["v1"]["moved"] == 2
    assert (m["worse"], m["keep"], m["worse_repeat"]) == (2, round(4 / 6, 4), ["01:5:2"])
    assert "keep_hold" not in m
    h = P.summarize({"v1": r, "v1@hold": r})                                   # 带记账的臂另算，不进 keep
    assert (h["worse"], h["keep"], h["worse_hold"], h["keep_hold"], h["moved_hold"]) == (1, round(2 / 3, 4), 1, round(2 / 3, 4), 2)
    assert P.parse_arm("hs2@hold") == ("hs", 2)


def test_is_lost_flags_column_with_half_bad_cells_or_many_splits():
    """整列跟丢（lost_cols）：劈字或错切格 ≥ 一半，或劈字 ≥ 10；一两格错、整列少一格都不算。"""
    from open_guji_cv.eval.cut_bench import is_lost
    assert not is_lost(22, 22, 0) and not is_lost(22, 20, 2) and not is_lost(22, 12, 3)   # 好列、错两格、错 10 格
    assert is_lost(22, 11, 0)            # 错切格 ≥ 一半
    assert is_lost(22, 22, 11)           # 劈字 ≥ 一半
    assert is_lost(40, 40, 10)           # 劈字 ≥ 10（不到一半也算）
    assert not is_lost(40, 40, 9)
    assert not is_lost(0, 0, 0)          # 没有金标格


def test_by_vol_scores_each_volume_separately():
    """cut-2d 按册出分（CV0 2026-12-03）：总分照出，另给每册 n／col_exact／lost_cols／lost_list。"""
    from open_guji_cv.eval.benches import cut as C
    cols = {"1:5:1": {"exact": True}, "1:5:2": {"exact": False}, "2:7:1": {"exact": True}, "2:7:2": {"exact": True}, "2:7:3": {"exact": False}}
    r = C.by_vol(cols, ["1:5:2", "2:7:3"])
    assert r == {"1": {"n": 2, "col_exact": 0.5, "lost_cols": 1, "lost_list": ["1:5:2"], "pinned_columns": 0},
                 "2": {"n": 3, "col_exact": 0.6667, "lost_cols": 1, "lost_list": ["2:7:3"], "pinned_columns": 0}}
    cols["2:7:4"] = {"exact": False, "pinned": True}        # 人定切分的列不进分母，另报个数
    r = C.by_vol(cols, ["1:5:2", "2:7:3"])
    assert r["2"]["n"] == 3 and r["2"]["col_exact"] == 0.6667 and r["2"]["pinned_columns"] == 1
    assert C.by_vol({}, []) == {}


def _lost_spec(overrides):
    from open_guji_cv.eval import bench as B
    return B.BenchSpec(id="t-bv", title="t", steps=("s",), owner="CV2", gold="x/y", needs=("gold",), primary="col_exact",
                       run=lambda c: c.work, score=lambda c, p: None, guards=(B.Guard("lost_cols", "max", 0),),
                       guard_overrides={"bk": overrides})


def _res(by_vol):
    from open_guji_cv.eval import bench as B
    m = {"col_exact": 0.9, "lost_cols": sum(v["lost_cols"] for v in by_vol.values()), "by_vol": by_vol}
    return B.BenchResult("t-bv", "bk", list(by_vol), m, "col_exact")


def test_guard_overrides_by_vol():
    """按册门：总门＝各册门之和，各册的门写进 by_vol[册].guards；没写的册用护栏缺省 0；册越线整体 regressed。"""
    from open_guji_cv.eval import bench as B
    bv = {"1": {"n": 10, "col_exact": 0.9, "lost_cols": 4, "lost_list": []}, "2": {"n": 10, "col_exact": 0.9, "lost_cols": 0, "lost_list": []}}
    r = B.apply_guards(_lost_spec({"by_vol": {"1": {"lost_cols": 4}}}), _res(bv))
    g = {x["metric"]: x for x in r.guards}
    pv = {v: r.metrics["by_vol"][v]["guards"][0] for v in ("1", "2")}
    assert r.status == "ok" and g["lost_cols"]["limit"] == 4 and pv["1"]["limit"] == 4 and pv["2"]["limit"] == 0 and pv["2"]["status"] == "ok"
    bv["2"]["lost_cols"] = 1                      # 册 2 本来 0，出了一列：总数 5>4 与册 2 一行都红
    r = B.apply_guards(_lost_spec({"by_vol": {"1": {"lost_cols": 4}}}), _res(bv))
    assert r.status == "regressed" and r.metrics["by_vol"]["2"]["guards"][0]["status"] == "regressed"
    bv["1"]["lost_cols"], bv["2"]["lost_cols"] = 3, 1        # 总数 4 没超总门 5、册 2 超了：不能被册 1 的余量盖住
    r = B.apply_guards(_lost_spec({"by_vol": {"1": {"lost_cols": 4}}}), _res(bv))
    assert r.status == "regressed"
    # 没写 by_vol 的旧写法不变：书级 {"lost_cols": 4} 只管总数，不出分册行
    r = B.apply_guards(_lost_spec({"lost_cols": 4}), _res({"1": dict(bv["1"], lost_cols=4), "2": dict(bv["2"], lost_cols=0)}))
    assert r.status == "ok" and [x["metric"] for x in r.guards] == ["lost_cols"] and "guards" not in r.metrics["by_vol"]["1"]


def test_two_volumes_use_their_own_book_config(tmp_path):
    """两册书层配置不同时各册用自己的（脉经 1 不开判官、2 开）：`ctx.real_kv(step, 册)` 逐册读 `books/<册>.yaml`，互不串。"""
    from open_guji_cv.eval import bench as B
    books = tmp_path / "data" / "books"
    books.mkdir(parents=True)
    (books / "1.yaml").write_text("id: '1'\nraw_dir: raw\nparams:\n  row_segment: {boundary_net_p: 0.01}\n", encoding="utf-8")
    (books / "2.yaml").write_text("id: '2'\nraw_dir: raw\nparams:\n  row_segment: {boundary_net: boundary_net_shiji_v1, boundary_net_p: 0.05}\n",
                                  encoding="utf-8")
    ctx = B.BenchCtx("bk", ["1", "2"], tmp_path / "w", {"data": str(tmp_path / "data")})
    k1, k2 = ctx.real_kv("row_segment", "1"), ctx.real_kv("row_segment", "2")
    assert "boundary_net" not in k1 and k2["boundary_net"] == "boundary_net_shiji_v1"
    assert k1["boundary_net_p"] == 0.01 and k2["boundary_net_p"] == 0.05
    assert ctx.config_src("1") == "book:bk/1" and ctx.config_src("2") == "book:bk/2"


def test_ai_level_columns_scored_separately(tmp_path):
    """ai 级列（review 里 actor_level=ai、无人看过）不进主分，单独报 by_actor.ai；include_ai 并回（sheldon 12-06）。"""
    b, prod = _bench(tmp_path)
    f = b / "gold" / "01-0005.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines()]
    for r in rows[:2]:                       # 第 1 列（坏列）、第 2 列标 ai 级
        r["label_origin"] = "checked"
        r["review"] = [{"round": "r1", "label": "ok", "actor_level": "ai"}]
    rows[2]["review"] = [{"round": "r1", "actor_level": "ai"}, {"round": "r2", "actor_level": "human"}]   # 人也看过：算主分
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    r = cut_bench.score_dir(b, prod.parent)
    assert r["columns"] == 2 and r["L2_col_exact"] == 2
    assert r["by_actor"]["ai"] == {"columns": 2, "L1_count_ok": 1, "L2_col_exact": 1}
    r2 = cut_bench.score_dir(b, prod.parent, include_ai=True)
    assert r2["columns"] == 4 and r2["L2_col_exact"] == 3 and r2["by_actor"]["ai"]["columns"] == 0


def test_pinned_exact_on_production_products(tmp_path):
    """出 v0.1 硬闸②：钉列对生产产物（带钉）逐列比金标；坏列要列名，未钉列单独报，整册另给。"""
    b, prod = _bench(tmp_path)
    d = tmp_path / "data" / "feedback" / "verdicts" / "char-segmentation" / "manual-cells"
    d.mkdir(parents=True)
    (d / "items.jsonl").write_text(
        json.dumps({"anchor": {"book": "01", "page": 5, "col": 1}, "status": "active"}) + "\n"
        + json.dumps({"anchor": {"book": "01", "page": 5, "col": 2}, "status": "active"}) + "\n")
    r = cut_bench.pinned_exact(b, prod.parent, tmp_path / "data")
    assert r["pinned"] == {"n": 2, "exact": 1, "bad": ["01:5:1"]}          # 第 1 列产物少一格＝钉没钉对或金标错
    assert r["free"] == {"n": 2, "exact": 2, "bad": []} and r["whole"] == {"n": 4, "exact": 3}
