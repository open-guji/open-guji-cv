"""Step3 自动配页 `pins` 档（史記文淵閣本）：按逐页钉位表直接出本册格位表，不做墨量配页。"""
import json

import pytest

from open_guji_cv.steps import row_segment_pagemap as pm


def _rec(rid, cols):
    return {"id": rid, "cols": cols}


def _col(no, start, s, zm=False):
    c = {"no": no, "runs": [{"t": "text", "start": start, "s": s}]}
    if zm:
        c["zm"] = True
    return c


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    dz = tmp_path / "daizhige"
    dz.mkdir()
    recs = [
        _rec("0243-0001", [_col(0, 0, "天地"), _col(1, -1, "玄"), _col(8, 2, "黃"), _col(9, 0, "臣某", zm=True)]),
        _rec("0243-0002", [_col(7, 0, "宇宙洪荒")]),
    ]
    (dz / "0243.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                                   encoding="utf-8")
    pins = [{"book": "04", "page": 3, "head": "0243-0001 243-1a h0"},
            {"book": "04", "page": 4, "head": "0243-0001 243-1a h1"},
            {"book": "05", "page": 2, "head": "0243-0002 243-1b h0"}]
    (tmp_path / "page_pins.jsonl").write_text("\n".join(json.dumps(p) for p in pins) + "\n", encoding="utf-8")
    import open_guji_cv.core.workspace as ws
    monkeypatch.setattr(pm, "_dz_dir", lambda: dz)
    monkeypatch.setattr(ws, "corpus_path", lambda name: tmp_path / name)
    pm._SRC_SHA.clear()
    return tmp_path


def test_build_from_pins_uses_eight_columns_and_skips_roster(corpus):
    rows = pm.build_from_pins("04", "page_pins.jsonl")
    got = {(r["page"], r["col"]): (r["slots"], r["raised"], r["dzg"]) for r in rows}
    assert got == {
        (3, 1): ([1, 2], 0, "0243-0001h0"),
        (3, 2): ([-1], 1, "0243-0001h0"),
        (4, 1): ([3], 0, "0243-0001h1"),        # no=8 → 后半叶第 1 列；no=9 职名列不写
    }
    assert [(r["page"], r["col"]) for r in pm.build_from_pins("05", "page_pins.jsonl")] == [(2, 8)]


def test_fingerprint_only_follows_own_pins(corpus):
    a = pm.fingerprint("04", "page_pins.jsonl")
    b = pm.fingerprint("05", "page_pins.jsonl")
    p = corpus / "page_pins.jsonl"
    p.write_text(p.read_text(encoding="utf-8") + json.dumps({"book": "05", "page": 3, "head": "0243-0002 243-1b h1"}) + "\n",
                 encoding="utf-8")
    assert pm.fingerprint("04", "page_pins.jsonl") == a
    assert pm.fingerprint("05", "page_pins.jsonl") != b


def test_pins_params_need_pins_path_and_dump_only_when_on():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    with pytest.raises(ValueError):
        RowSegmentParams(page_map="pins")
    on = RowSegmentParams(page_map="pins", page_map_pins="page_pins.jsonl", page_map_fingerprint="x")
    d = on.model_dump()
    assert d["page_map_pins"] == "page_pins.jsonl" and on.layout_prior == ""
    assert "page_map_pins" not in RowSegmentParams().model_dump()
    assert "page_map_pins" not in RowSegmentParams(page_map="strict").model_dump()


def test_fingerprint_ignores_source_files_the_book_does_not_pin(corpus):
    """往 daizhige 目录加别的册用的源文件（史記 0243→0244，2026-11-12）不牵连没钉它的册；钉了的册要变。"""
    dz = corpus / "daizhige"
    a4, a5 = pm.fingerprint("04", "page_pins.jsonl"), pm.fingerprint("05", "page_pins.jsonl")
    assert [f.name for f in pm.book_source_files("04", "page_pins.jsonl")] == ["0243.jsonl"]
    (dz / "0244.jsonl").write_text(json.dumps(_rec("0244-0001", [_col(0, 0, "日月")]), ensure_ascii=False) + "\n",
                                   encoding="utf-8")
    pm._SRC_SHA.clear()
    assert pm.fingerprint("04", "page_pins.jsonl") == a4
    assert pm.fingerprint("05", "page_pins.jsonl") == a5
    p = corpus / "page_pins.jsonl"
    p.write_text(p.read_text(encoding="utf-8") + json.dumps({"book": "18", "page": 1, "head": "0244-0001 244-1a h0"}) + "\n",
                 encoding="utf-8")
    assert [f.name for f in pm.book_source_files("18", "page_pins.jsonl")] == ["0244.jsonl"]
    assert pm.fingerprint("04", "page_pins.jsonl") == a4
    assert pm.book_source_files("99", "page_pins.jsonl") == []


def test_build_from_pins_row_offset_shifts_columns_across_leaves(corpus):
    """钉位 row_offset（12-17，汉书23）：第 c 列对半叶头后第 c−1+offset 列，可跨记录；没有的位不出行，dzg 记列自己的半叶。"""
    p = corpus / "page_pins.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in [
        {"book": "06", "page": 1, "head": "0243-0001 243-1a h0", "row_offset": 1},
        {"book": "06", "page": 2, "head": "0243-0001 243-1a h1", "row_offset": -1},
        {"book": "06", "page": 3, "head": "0243-0001 243-1a h1", "row_offset": 8},
        {"book": "06", "page": 4, "head": "0243-0001 243-1a h0", "row_offset": 0}]) + "\n", encoding="utf-8")
    got = {(r["page"], r["col"]): (r["slots"], r["dzg"]) for r in pm.build_from_pins("06", "page_pins.jsonl")}
    assert got == {
        (1, 1): ([-1], "0243-0001h0"),          # 第 1 列对 no=1（玄）
        (1, 8): ([3], "0243-0001h1"),           # 第 8 列对 no=8（黃），已在后半叶
        (2, 2): ([3], "0243-0001h1"),           # 头在后半叶、offset −1：第 2 列对 no=8
        (3, 8): ([1, 2, 3, 4], "0243-0002h0"),   # offset 8：第 8 列跨到下一记录 no=7（宇宙洪荒）
        (4, 1): ([1, 2], "0243-0001h0"), (4, 2): ([-1], "0243-0001h0"),     # offset 0＝原样
    }
