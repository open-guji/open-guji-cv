# -*- coding: utf-8 -*-
"""Unit tests for W12 PROBE_ONLY edge_clip_suspect detector, policy wiring, and DEC metric."""
from __future__ import annotations

import json
import subprocess
import sys

from PIL import Image, ImageDraw

from open_guji_cv.eval import decide_stats as ds
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
from open_guji_cv.steps import admit_policy as AP
from open_guji_cv.steps import cell_signals as CS
from open_guji_cv.steps.cell_detectors import clip as EC


def _make_blank_png(tmp_path, name: str, size: tuple[int, int] = (400, 200)) -> tuple[Image.Image, object]:
    img = Image.new("L", size, 255)
    path = tmp_path / name
    img.save(path)
    return img, path


def test_clip_module_lazy_imports():
    """clip.py top-level imports must stay pure stdlib (no numpy/cv2/PIL/scipy/admit)."""
    import ast
    from pathlib import Path

    clip_path = Path(EC.__file__)
    tree = ast.parse(clip_path.read_text(encoding="utf-8"))
    top_imports: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_imports.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            top_imports.add(node.module.split(".")[0])
    forbidden = {"numpy", "cv2", "PIL", "scipy", "admit_score", "admit_policy", "seed_admit"}
    assert not (top_imports & forbidden), sorted(top_imports & forbidden)
    # Also verify executing clip.py standalone doesn't pull heavy libs into sys.modules
    code = (
        "import importlib.util, sys; "
        f"spec = importlib.util.spec_from_file_location('_clip_standalone', {str(clip_path)!r}); "
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); "
        "bad = [m for m in ('numpy', 'cv2', 'PIL', 'scipy') if m in sys.modules]; "
        "assert not bad, bad"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr or res.stdout


def test_detect_edge_clip_cell_positive_bottom_and_top(tmp_path):
    """Synthetic PNG bottom/top horizontal clipped bars trigger detect_edge_clip_cell."""
    img, path = _make_blank_png(tmp_path, "pos_bottom.png", (400, 200))
    draw = ImageDraw.Draw(img)
    # rs_bbox_tl=(100, 20, 200, 120) -> bw=100; cs_bbox_tl=(100, 20, 200, 104) -> drop=16px
    # Bar inside outer band [104, 120): width=80 (w_frac=0.8), height=8 (aspect=10.0), dist=0,
    # f2_nonbr = (80*8)/(100*16) = 0.40 >= 0.35, full_cc_w = 80 = 0.8 * bw < 1.5 * bw.
    draw.rectangle([110, 104, 189, 111], fill=0)
    img.save(path)
    loaded = Image.open(path)

    hit = EC.detect_edge_clip_cell(
        loaded,
        cs_bbox_tl=(100, 20, 200, 104),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=False,
        is_last=True,
    )
    assert hit is not None
    assert hit["side"] == "bottom"
    assert hit["drop_px"] == 16.0
    assert hit["w_frac"] == 0.8
    assert hit["dist"] == 0.0
    assert hit["aspect"] == 10.0
    assert hit["f2_nonbr"] == 0.4

    # Stronger f2_nonbr=0.6 bar (height=12, width=80, drop=16)
    img2, path2 = _make_blank_png(tmp_path, "pos_bottom_60.png", (400, 200))
    ImageDraw.Draw(img2).rectangle([110, 104, 189, 115], fill=0)
    img2.save(path2)
    hit2 = EC.detect_edge_clip_cell(
        Image.open(path2),
        cs_bbox_tl=(100, 20, 200, 104),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=False,
        is_last=True,
    )
    assert hit2 is not None and hit2["f2_nonbr"] == 0.6

    # Top bar clip (is_first=True)
    img3, path3 = _make_blank_png(tmp_path, "pos_top.png", (400, 200))
    ImageDraw.Draw(img3).rectangle([110, 28, 189, 35], fill=0)
    img3.save(path3)
    hit_top = EC.detect_edge_clip_cell(
        Image.open(path3),
        cs_bbox_tl=(100, 36, 200, 120),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=True,
        is_last=False,
    )
    assert hit_top is not None
    assert hit_top["side"] == "top"
    assert hit_top["dist"] == 0.0
    assert hit_top["w_frac"] == 0.8


def test_detect_edge_clip_cell_negatives(tmp_path):
    """Interior cell, full-page border, tiny drop, and neighbor-masked ink all return None."""
    # Base positive bar image
    img, path = _make_blank_png(tmp_path, "bar.png", (400, 200))
    ImageDraw.Draw(img).rectangle([110, 104, 189, 111], fill=0)
    img.save(path)
    bar_img = Image.open(path)

    # 1. Interior cell (is_last=False, is_first=False)
    assert EC.detect_edge_clip_cell(
        bar_img,
        cs_bbox_tl=(100, 20, 200, 104),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=False,
        is_last=False,
    ) is None

    # 2. Full-page bottom border (full_cc_w = 360 >= 1.5 * 100)
    img_b, path_b = _make_blank_png(tmp_path, "border.png", (400, 200))
    ImageDraw.Draw(img_b).rectangle([20, 104, 379, 111], fill=0)
    img_b.save(path_b)
    assert EC.detect_edge_clip_cell(
        Image.open(path_b),
        cs_bbox_tl=(100, 20, 200, 104),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=False,
        is_last=True,
    ) is None

    # 3. Tiny drop (drop = 4px < 10px)
    img_t, path_t = _make_blank_png(tmp_path, "tiny.png", (400, 200))
    ImageDraw.Draw(img_t).rectangle([110, 116, 189, 119], fill=0)
    img_t.save(path_t)
    assert EC.detect_edge_clip_cell(
        Image.open(path_t),
        cs_bbox_tl=(100, 20, 200, 116),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[],
        is_first=False,
        is_last=True,
    ) is None

    # 4. Neighbor ink masked out
    assert EC.detect_edge_clip_cell(
        bar_img,
        cs_bbox_tl=(100, 20, 200, 104),
        rs_bbox_tl=(100, 20, 200, 120),
        neighbor_bboxes_tl=[(100, 104, 200, 120)],
        is_first=False,
        is_last=True,
    ) is None


def test_page_edge_clip_candidates_and_missing_inputs(tmp_path):
    """page_edge_clip_candidates handles missing inputs and checks only end char non-sub cells."""
    img, path = _make_blank_png(tmp_path, "page.png", (400, 200))
    # Width=400. Top-right bbox [100, y0, 199, y1] maps to TL [200, y0, 300, y1+1].
    # Place bottom bar inside TL x=[210, 289], y=[104, 111].
    ImageDraw.Draw(img).rectangle([210, 104, 289, 111], fill=0)
    img.save(path)
    loaded = Image.open(path)

    assert EC.page_edge_clip_candidates(None, [{"col": 1}], [{"col": 1}]) == {}
    assert EC.page_edge_clip_candidates(loaded, [{"col": 1}], None) == {}
    assert EC.page_edge_clip_candidates(loaded, [], [{"col": 1}]) == {}

    char_cols = [
        {
            "col": 1,
            "chars": [
                {"id": "b:1:1:1", "slot": 1, "sub": None, "cell_type": "char", "bbox_page": [100, 10, 199, 49]},
                {"id": "b:1:1:2", "slot": 2, "sub": None, "cell_type": "char", "bbox_page": [100, 50, 199, 103]},
                {"id": "b:1:1:2a", "slot": 2, "sub": "a", "cell_type": "char", "bbox_page": [100, 104, 149, 119]},
            ],
        }
    ]
    rs_cols = [
        {
            "col": 1,
            "cells": [
                {"slot": 1, "sub": None, "quad_page": [[100, 10], [199, 10], [199, 49], [100, 49]]},
                {"slot": 2, "sub": None, "quad_page": [[100, 50], [199, 50], [199, 119], [100, 119]]},
            ],
        }
    ]
    hits = EC.page_edge_clip_candidates(loaded, char_cols, rs_cols)
    assert list(hits.keys()) == ["b:1:1:2"]
    assert hits["b:1:1:2"]["side"] == "bottom"


def test_probe_edge_clip_disagrees():
    """Unanimous ref=coord=lib_top1=char excluded; any disagreement included."""
    clip_hits = {
        "b:1:1:1": {"side": "bottom"},
        "b:1:1:2": {"side": "bottom"},
        "b:1:1:3": {"side": "top"},
        "b:1:1:4": {"side": "bottom"},
    }
    recs = [
        {"id": "b:1:1:1", "char": "甲"},
        {"id": "b:1:1:2", "char": "乙"},
        {"id": "b:1:1:3", "char": "丙"},
        {"id": "b:1:1:4", "char": "丁"},
        {"id": "b:1:1:5", "char": "戊"},  # not in clip_hits
    ]
    align_map = {
        "b:1:1:1": {"align_char": "甲"},
        "b:1:1:2": {"align_char": "己"},  # ref disagrees
        "b:1:1:3": {"align_char": "丙"},
        "b:1:1:4": {"align_char": "丁"},
        "b:1:1:5": {"align_char": "庚"},
    }
    coord_map = {
        "b:1:1:1": "甲",
        "b:1:1:2": "乙",
        "b:1:1:3": "辛",  # coord disagrees
        "b:1:1:4": "丁",
    }
    gm_map = {
        "b:1:1:1": {"candidates": [["甲", 0.9]]},
        "b:1:1:2": {"candidates": [["乙", 0.9]]},
        "b:1:1:3": {"candidates": [["丙", 0.9]]},
        "b:1:1:4": {"candidates": [["壬", 0.9]]},  # lib_top1 disagrees
    }
    assert EC.probe_edge_clip_disagrees(
        clip_hits, recs, align_map=align_map, coord_map=coord_map, gm_map=gm_map
    ) == ["b:1:1:2", "b:1:1:3", "b:1:1:4"]


def test_cell_signals_and_policy_probe_only_never_changes_admit():
    """probe_edge_clip emits probe:edge_clip_suspect, writes trace, and never changes admit/char/channel."""
    for base_admit, base_char, base_chan in ((True, "甲", "match_ref"), (False, None, None)):
        for mode in ("compat", "shadow", "engine"):
            rec = AdmitRec(
                id="b:1:1:9",
                slot=9,
                admit=base_admit,
                char=base_char,
                channel=base_chan,
                evidence={"probe_edge_clip": {"side": "bottom", "drop_px": 16.0}},
            )
            sig = CS.extract_cell_signals(rec)
            assert "probe:edge_clip_suspect" in sig.probes

            res = AP.decide_admit(
                sig,
                mode=mode,
                current_admit=base_admit,
                current_char=base_char,
                current_channel=base_chan,
            )
            assert res.admit is base_admit
            assert res.char == base_char
            assert res.channel == base_chan
            assert "edge_clip_suspect" in res.triggered_rules

            page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
            AP.apply_policy_page(page, mode=mode)
            assert rec.admit is base_admit
            assert rec.char == base_char
            assert rec.channel == base_chan
            dt = rec.evidence.get("decision_trace")
            assert isinstance(dt, dict)
            assert "edge_clip_suspect" in dt["hits"]


def test_decide_stats_probe_edge_clip_missing_and_present(tmp_path):
    """decide_stats emits None+MISSING when absent, 0 when trace present, exact count when hit."""
    # Case 1: absent
    b1 = tmp_path / "bk_miss"
    (b1 / "char_decide").mkdir(parents=True)
    (b1 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": [
            {"id": "bk_miss:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}},
        ]}]}}),
        "utf-8",
    )
    st1 = ds.decide_stats(b1)
    assert st1[("decide_evidence", "probe_edge_clip_suspect_cells")].value is None
    rows1 = {x["tag"]: x for x in ds.to_tvq("bk_miss", "1", st1, "2026-12-27T00:00:00Z")}
    assert rows1["BOOK.bk_miss.1.DEC.PROBE_EDGE_CLIP_SUSPECT_CELLS"]["value"] is None
    assert rows1["BOOK.bk_miss.1.DEC.PROBE_EDGE_CLIP_SUSPECT_CELLS"]["quality"] == "MISSING"

    # Case 2: decision_trace present, 0 hits
    b2 = tmp_path / "bk_zero"
    (b2 / "char_decide").mkdir(parents=True)
    (b2 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": [
            {"id": "bk_zero:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref",
             "evidence": {"decision_trace": {"hits": []}}},
        ]}]}}),
        "utf-8",
    )
    st2 = ds.decide_stats(b2)
    assert st2[("decide_evidence", "probe_edge_clip_suspect_cells")].value == 0

    # Case 3: hit via evidence.probe_edge_clip, via decision_trace.hits, and via both (counted once!)
    b3 = tmp_path / "bk_hit"
    (b3 / "char_decide").mkdir(parents=True)
    (b3 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": [
            {"id": "bk_hit:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref",
             "evidence": {"probe_edge_clip": {"side": "bottom"}}},
            {"id": "bk_hit:1:1:2", "slot": 2, "admit": True, "char": "乙", "channel": "match_ref",
             "evidence": {"decision_trace": {"hits": ["edge_clip_suspect"]}}},
            {"id": "bk_hit:1:1:3", "slot": 3, "admit": True, "char": "丙", "channel": "match_ref",
             "evidence": {"probe_edge_clip": {"side": "top"}, "decision_trace": {"hits": ["edge_clip_suspect"]}}},
            {"id": "bk_hit:1:1:4", "slot": 4, "admit": True, "char": "丁", "channel": "match_ref",
             "evidence": {"decision_trace": {"hits": ["ai_pin_pair_check"]}}},
        ]}]}}),
        "utf-8",
    )
    st3 = ds.decide_stats(b3)
    assert st3[("decide_evidence", "probe_edge_clip_suspect_cells")].value == 3
    rows3 = {x["tag"]: x for x in ds.to_tvq("bk_hit", "1", st3, "2026-12-27T00:00:00Z")}
    assert rows3["BOOK.bk_hit.1.DEC.PROBE_EDGE_CLIP_SUSPECT_CELLS"]["value"] == 3
    assert rows3["BOOK.bk_hit.1.DEC.PROBE_EDGE_CLIP_SUSPECT_CELLS"]["quality"] == "GOOD"
