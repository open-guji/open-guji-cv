"""row_segment `lattice` 逐线候选（影子键，2026-12-01 CV2 Q5 续；跨板块接口第二节）：候选来源与成本上限、
关着产物逐字节不变（新字段不落盘、参数不进 dump）、主链不读。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.seg import lattice as L
from open_guji_cv.steps import row_segment as RS


def _cell(slot, y0, y1, x0=0, x1=100, kind="char", sub=None):
    return NS(slot=slot, y0=float(y0), y1=float(y1), x0=float(x0), x1=float(x1), kind=kind, sub=sub)


def _col(blocks, h=1000, w=100):
    """白底列图，`blocks` 里每段 (y0, y1) 涂满墨。"""
    img = np.full((h, w), 255, np.uint8)
    for y0, y1 in blocks:
        img[y0:y1, 10:90] = 0
    return img


def test_off_by_default_no_new_keys():
    from open_guji_cv.core import retired_params as rp
    from open_guji_cv.products.kinds.cells import ColumnCells
    d = RS.RowSegmentParams(cut_judge="rule").model_dump()
    assert not {k for k in d if k.startswith("lattice")}
    assert not {k for k in RS.RowSegmentParams.model_fields if k.startswith("lattice")}
    assert rp.check_layer({"row_segment": {"lattice": False, "lattice_win": 0.6}}, "test") == {"row_segment": {}}
    js = ColumnCells(col=1, ok=True, n_body_slots=3).model_dump_json()
    assert "lattice" not in js
    rows = [{"lid": "m1000", "track": "main", "y": 100.0, "origin": "cur+gap", "feat": {"ink": 0.0, "cross": 0}, "near_k": 0},
            {"lid": "m1500", "track": "main", "y": 150.0, "origin": "valley", "feat": {"ink": 0.1, "cross": 9, "seam_ink": 2,
                                                                                      "judge": 0.4}, "near_k": 1, "removable": True}]
    c = ColumnCells(col=1, ok=True, n_body_slots=3, lattice=L.pack(rows), lattice_n_hint=3)
    d = json.loads(c.model_dump_json())
    assert d["lattice_n_hint"] == 3 and d["lattice"][0]["origin"] == ["cg", "v"]
    back = ColumnCells.model_validate(d).lattice_rows()
    assert back[0] == rows[0] and back[1] == rows[1], "落盘的平行数组要能逐条还原（含 lid）"


def test_current_lines_gaps_and_ids():
    # 四个字，第 2、3 字之间的现役线切歪了（切在第 3 字身上），真缝在 395–405
    img = _col([(110, 190), (210, 390), (410, 590), (610, 690)])
    cells = [_cell(1, 100, 200), _cell(2, 200, 450), _cell(3, 450, 600), _cell(4, 600, 700)]
    lat = L.column_lattice(img, (0, 100), cells, 150.0)
    assert {r["track"] for r in lat} == {"main"}
    cur = [r for r in lat if "cur" in r["origin"]]
    assert [r["y"] for r in cur] == [100.0, 200.0, 450.0, 600.0, 700.0]
    assert any("gap" in r["origin"] and 394 <= r["y"] <= 406 for r in lat), "真缝要进候选"
    assert len({r["lid"] for r in lat}) == len(lat)
    wrong = next(r for r in cur if r["y"] == 450.0)
    assert wrong["feat"]["cross"] > 0 and wrong["near_k"] == 2
    assert all(set(r) <= {"lid", "track", "y", "origin", "feat", "near_k", "removable"} for r in lat)
    assert L.unpack(L.pack(lat)) == lat


def test_cost_cap():
    rng = np.random.default_rng(0)
    img = np.full((2200, 100), 255, np.uint8)
    for y in range(100, 2100, 14):                       # 满列细横笔：墨谷极密
        img[y:y + 7, 10:90] = 0
    cells = [_cell(i + 1, 100 + 100 * i, 200 + 100 * i) for i in range(20)]
    lat = L.column_lattice(img, (0, 100), cells, 100.0, per_win=4, max_mult=4.0)
    n_cur = sum("cur" in r["origin"] for r in lat)
    assert n_cur == 21 and len(lat) <= 4 * n_cur
    for k in range(21):
        assert sum(1 for r in lat if r["near_k"] == k and "cur" not in r["origin"]) <= 4
    full = L.column_lattice(img, (0, 100), cells, 100.0, select=False)
    assert len(full) > len(lat)
    del rng


def test_jiazhu_two_tracks():
    img = _col([(110, 190), (410, 490)])
    img[210:290, 55:95] = 0; img[310:390, 55:95] = 0      # 右半行两个小字
    img[210:390, 5:45] = 0                                # 左半行一个长字
    cells = [_cell(1, 100, 200), _cell(2, 200, 300, 50, 100, "jiazhu_a", "a"), _cell(2, 300, 400, 50, 100, "jiazhu_a", "a"),
             _cell(2, 200, 400, 0, 50, "jiazhu_b", "b"), _cell(3, 400, 500)]
    lat = L.column_lattice(img, (0, 100), cells, 100.0)
    assert {r["track"] for r in lat} == {"jiazhu_a", "jiazhu_b"}
    a = [r["y"] for r in lat if r["track"] == "jiazhu_a" and "cur" in r["origin"]]
    b = [r["y"] for r in lat if r["track"] == "jiazhu_b" and "cur" in r["origin"]]
    assert a == [100.0, 200.0, 300.0, 400.0, 500.0] and b == [100.0, 200.0, 400.0, 500.0]
    assert len({r["lid"] for r in lat}) == len(lat)


def test_guard_main_chain_does_not_read_lattice():
    """守卫（CV0 12-01）：`ColumnCells.lattice` 是影子键，挑路证明有效之前主链谁都不读（cell_shrink 也算）。
    允许出现 `.lattice`／`["lattice"]` 的只有出它的 row_segment、seg/lattice、产物定义和 eval。名单只在三方对过以后加。"""
    allow = ("open_guji_cv/steps/row_segment.py", "open_guji_cv/seg/lattice.py", "open_guji_cv/products/kinds/cells.py",
             "open_guji_cv/core/retired_params.py", "open_guji_cv/eval/")
    pat = re.compile(r"\.lattice\b(?!_)|[\"']lattice[\"']\s*\]|\.get\(\s*[\"']lattice[\"']|\blattice_n_hint\b|\blattice_rows\b")
    root = Path(RS.__file__).resolve().parents[2]
    bad = []
    for f in sorted((root / "open_guji_cv").rglob("*.py")):
        rel = f.relative_to(root).as_posix()
        if rel.startswith(allow):
            continue
        if pat.search(f.read_text(encoding="utf-8")):
            bad.append(rel)
    assert not bad, "主链读了影子键 lattice：" + "；".join(bad)
