# -*- coding: utf-8 -*-
import json
from pathlib import Path

from open_guji_cv.eval.decide_bench.alt_remap import alt_remap, compare_col_slots


def _q(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def test_compare_col_slots_by_box_iou_handles_jiazhu_order_and_shift():
    # 主切与备选夹注排序不同且备选多一格：按框 IoU 比，同物理格不算错开
    main = [
        {"id": "01:10:4:1", "bbox_page": [0, 0, 10, 10]},
        {"id": "01:10:4:2", "bbox_page": [0, 20, 10, 30]},
        {"id": "01:10:4:3a", "bbox_page": [5, 40, 10, 50]},
    ]
    alt = [
        {"id": "01:10:4:-1", "bbox_page": [0, 0, 10, 10]},     # 物理同 1，格号 -1 → shifted_slot
        {"id": "01:10:4:3a", "bbox_page": [5, 40, 10, 50]},    # 顺序前移但框相同 → same_slot
        {"id": "01:10:4:2", "bbox_page": [0, 20, 10, 30]},     # same_slot
        {"id": "01:10:4:99", "bbox_page": [0, 100, 10, 110]},  # 无主切框 → alt_only
    ]
    res = {r["alt"]: r for r in compare_col_slots(alt, main)}
    assert res["-1"]["kind"] == "shifted_slot" and res["-1"]["main"] == "1"
    assert res["3a"]["kind"] == "same_slot" and res["3a"]["main"] == "3a"
    assert res["2"]["kind"] == "same_slot" and res["2"]["main"] == "2"
    assert res["99"]["kind"] == "alt_only" and res["99"]["main"] is None


def test_compare_col_slots_nobox_falls_back_to_slot_set():
    main = [{"id": "01:1:1:1"}, {"id": "01:1:1:2"}, {"id": "01:1:1:3a"}]
    alt = [{"id": "01:1:1:3a"}, {"id": "01:1:1:2"}, {"id": "01:1:1:4"}]
    res = {r["alt"]: r for r in compare_col_slots(alt, main)}
    assert res["3a"]["kind"] == "same_slot_nobox"
    assert res["2"]["kind"] == "same_slot_nobox"
    assert res["4"]["kind"] == "no_box_match"


def test_alt_remap_honors_json_str_alt_id_and_isolates_columns(tmp_path: Path):
    rs = tmp_path / "row_segment"
    rs.mkdir()
    cells = {
        "cells": {
            "columns": [
                {"col": 3, "cells": [{"slot": 1, "kind": "char", "quad_page": _q(0, 0, 10, 10)}]},
                {"col": 4, "cells": [{"slot": 1, "kind": "char", "quad_page": _q(0, 0, 10, 10)}]},
            ],
            "alt_columns": [
                {"col": 3, "alt_id": "a1", "cells": [{"slot": 1, "kind": "char", "quad_page": _q(50, 50, 60, 60)}]},
                {"col": 3, "alt_id": "a2", "cells": [{"slot": -1, "kind": "char", "quad_page": _q(0, 0, 10, 10)}]},
                {"col": 4, "alt_id": "a1", "cells": [{"slot": 9, "kind": "char", "quad_page": _q(90, 90, 100, 100)}]},
            ],
        }
    }
    (rs / "p0005.json").write_text(json.dumps(cells), encoding="utf-8")
    sa = {
        "page": 5,
        "alt_cols": {"3": "a2", "4": "a1"},   # JSON 串键 + 多份备选 a2
        "columns": [{"col": 3, "chars": [{"id": "01:5:3:-1"}]}],
    }
    rm = alt_remap(tmp_path, sa)
    assert rm == {
        "01:5:3:-1": "01:5:3:1",     # 匹配到 col 3 a2，不会退回 a1 或串到 col 4
        "01:5:4:9": "alt!01:5:4:9",  # col 4 找不到框 → alt!
    }
