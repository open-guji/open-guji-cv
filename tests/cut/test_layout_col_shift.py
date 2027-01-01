"""图和整理本错开一列时格位表挪回来（row_segment.layout_col_check，seg/col_shift）：漢書 23:5–7 人钉的偏移换图后过期（2027-01-01）。"""
import json
from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.seg import col_shift as cs
from open_guji_cv.steps import row_segment as rs
from open_guji_cv.steps import row_segment_pagemap as pm
from open_guji_cv.steps.row_segment import RowSegmentParams

N, P, W = 21, 60, 120


def _col_img(row: dict) -> np.ndarray:
    """按一行格位画一列：正文一个方块（压住中缝），夹注左右各一小块。"""
    g = np.full((N * P, W), 255, np.uint8)
    for s in row["slots"]:
        y = (s - 1) * P + 8
        for a, b in (((14, 48), (72, 106)) if s in row["notes"] else ((20, 100),)):
            g[y:y + 44, a:b] = 0
    return g


def _row(body: range, notes: range) -> dict:
    return {"slots": sorted([*body, *notes]), "notes": list(notes), "half": [], "raised": 0}


ROWS = {c: _row(range(1, 3 + c * 4 % 9), range(3 + c * 4 % 9, 12 + c * 4 % 9)) for c in range(0, 16)}       # 各列夹注位置都不同
PLAIN = {c: _row(range(1, 22), range(0)) for c in range(0, 10)}


def _at(rows, k):
    return {c: rows[c + k] for c in range(1, 9)}


def _marks(rows):
    return {c: cs.marks(_col_img(rows[c]), 0, W, 0, N * P, N) for c in range(1, 9)}


def test_pick_moves_table_to_where_the_page_agrees():
    opts = {k: _at(ROWS, k) for k in (-1, 0, 1)}
    k, why = cs.pick(_marks(ROWS), opts, 1)              # 钉了 +1，图说不偏
    assert k == 0 and "8 列赞成、0 列反对" in why
    assert cs.pick(_marks(ROWS), opts, 0) == (0, "")     # 本来就对：不动


def test_pick_keeps_still_when_page_cannot_tell():
    opts = {k: _at(PLAIN, k) for k in (-1, 0, 1)}
    assert not cs.differs(opts[0], opts[1])
    assert cs.pick(_marks(PLAIN), opts, 0) == (0, "")
    mixed = {c: ROWS[c] if c in (3, 4) else PLAIN[c] for c in range(0, 10)}      # 只有两列有夹注：赞成的列不够
    assert cs.pick(_marks(mixed), {k: _at(mixed, k) for k in (-1, 0, 1)}, 1)[0] in (0, 1)
    few = {c: m for c, m in _marks(ROWS).items() if c <= 4}
    assert cs.pick(few, {k: _at(ROWS, k) for k in (-1, 0, 1)}, 1) == (1, "")     # 能比的列太少


def _runs(row):
    return {"runs": [{"t": "text", "start": min(row["slots"]) - 1, "s": "字" * (len(row["slots"]) - len(row["notes"]))},
                     {"t": "note", "start": row["notes"][0] - 1, "r": [[0, "小" * len(row["notes"])]], "l": [[0, "注" * len(row["notes"])]]}]}


def test_step_swaps_only_this_page(tmp_path, monkeypatch):
    rows = ROWS
    (tmp_path / "a.jsonl").write_text(json.dumps({"id": "r1", "cols": [{"no": c, **_runs(rows[c])} for c in range(16)]}), encoding="utf-8")
    pins = tmp_path / "pins.jsonl"
    pins.write_text("\n".join(json.dumps({"book": "23", "page": p, "head": f"r1 x h{s}", "row_offset": k})
                              for p, s, k in ((5, 0, 1), (6, 1, 0))), encoding="utf-8")
    import open_guji_cv.core.workspace as ws
    monkeypatch.setattr(pm, "_dz_dir", lambda: tmp_path)
    monkeypatch.setattr(ws, "corpus_path", lambda name: tmp_path / name)
    monkeypatch.setattr("open_guji_cv.utils.daizhige.source_files", lambda d: [tmp_path / "a.jsonl"])
    layout = {(r["page"], r["col"]): r for r in pm.build_from_pins("23", "pins.jsonl")}
    k0, at = pm.page_shifts("23", 5, layout, "pins.jsonl")
    assert k0 == 1 and at(0)[1]["slots"] == rows[0]["slots"]
    p = NS(page_map="pins", page_map_pins="pins.jsonl", use_dzg_runs_spec=False)
    monkeypatch.setattr(rs, "_pm_pins", lambda p: p.page_map_pins)
    gate = NS(columns=[NS(col=c, admitted=True, border_top=0.0, border_bottom=float(N * P), content_x=(0, W)) for c in range(1, 9)])
    ctx = NS(book=NS(id="23"), image=lambda _n, key: _col_img(rows[int(str(key).split("c")[-1]) - 1]))
    got, note = rs._check_col_shift(layout, ctx, p, 5, gate, N)
    assert note.startswith(cs.FLAG) and "+1→+0" in note
    assert got[5, 1]["slots"] == rows[0]["slots"] and got[6, 1] is layout[6, 1]
    # 人改过的页（表行与按钉位重算的不一样）不去动
    edited = {**layout, (5, 2): {**layout[5, 2], "slots": [1]}}
    assert pm.page_shifts("23", 5, edited, "pins.jsonl") is None
    assert rs._check_col_shift(edited, ctx, p, 5, gate, N) == (edited, "")


def test_param_default_on_without_changing_fingerprint():
    a, off, on = RowSegmentParams(), RowSegmentParams(layout_col_check=False), RowSegmentParams(layout_col_check=True)
    assert a.layout_col_check and "layout_col_check" not in a.model_dump()
    assert type(off)(**off.model_dump()).layout_col_check is False
    assert on.model_dump()["layout_col_check_rev"] == cs.COL_SHIFT_REV
