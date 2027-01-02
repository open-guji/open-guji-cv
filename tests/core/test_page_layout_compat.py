"""`core/page_layout_compat`：旧写法 ⇄ page_layout 来回逐字段不变（第 2 步）。"""
from open_guji_cv.core.page_kinds import fold_layer
from open_guji_cv.core.page_layout import load_spec, resolve_page
from open_guji_cv.core.page_layout_compat import compile_params, from_params, roundtrip_diff


def _params(raw):
    return fold_layer("t", raw).get("params") or {}


def test_page_kinds_roundtrip_and_presets():
    p = _params({"page_kinds": {"cover": [1, "56-57"], "table": ["8-10"], "roster": [2, 9], "guanxian": [2],
                                "layout_off": ["5-6"], "juanshou": [3], "body": [4],
                                "table_cols": {12: ["1-3"]}, "roster_cols": {11: [2]}, "banxin_cols": {12: [8]}}})
    diffs, notes, layout = roundtrip_diff(p)
    assert diffs == [] and notes == []
    pages = layout["pages"]
    assert pages["56-57"] == "cover"
    assert pages["2"] == {"preset": "roster", "guanxian": "on"}      # 官衔页又走职名分支
    assert pages["9"] == {"preset": "table", "roster": "on", "cut": "off"}   # 旧写法表格页整页跳过，照旧
    assert pages["3"] == "juanshou"
    assert pages["12"]["columns"] == {"1": {"col_kind": "table"}, "2": {"col_kind": "table"},
                                      "3": {"col_kind": "table"}, "8": {"col_kind": "banxin"}}
    s = load_spec([("册", layout)])
    assert resolve_page(s, 8)["ruled"] == "grid" and resolve_page(s, 4).explicit("class")


def test_expected_cols_pages_all_five_steps():
    t = {"10": 9, "11": 9}
    p = {s: {"expected_cols_pages": dict(t)} for s in
         ("border_detect", "border_detect_gate", "column_geometry", "column_gate", "cut_gate")}
    diffs, notes, layout = roundtrip_diff(p)
    assert diffs == [] and notes == [] and layout["pages"]["10-11"] == {"cols": 9}


def test_expected_cols_pages_partial_left_alone():
    p = {"border_detect": {"expected_cols_pages": {5: 9}}, "cut_gate": {"expected_cols_pages": {5: 9}}}
    layout, rest, notes = from_params(p)
    assert layout == {} and rest == p and notes


def test_other_params_untouched():
    p = {"row_segment": {"jiazhu_net": True, "roster_pages": [3]}, "cell_shrink": {"ink_trim": 0.2}}
    layout, rest, _ = from_params(p)
    assert rest == {"row_segment": {"jiazhu_net": True}, "cell_shrink": {"ink_trim": 0.2}}
    assert compile_params(load_spec([("册", layout)])) == {"row_segment": {"roster_pages": [3]}}


def test_layout_hints_roundtrip():
    from open_guji_cv.core.page_layout_compat import from_layout_hints, layout_hints_diff
    raw = {"1-3": "skip", "31": {"cols": [12, 12]}, "18": {"cols": 12},
           "9": {"blocks": [{"box": [60, 900, 1530, 2780], "cols": 13}, {"box": [60, 180, 1530, 880], "kind": "skip"}]},
           "40": {"blocks": [{"kind": "skip"}, {"kind": "skip"}, {}]}, "9-24": {"pitch": 115},
           "35-36": {"pitch": [None, 143]}, "113": {"splits": [915]},
           "29": {"tree": {"h": [1, 2], "parts": [{"cols": 16}, {"v": [2, 14], "parts": [{"cols": 2}, {"cols": 14}]}]}},
           "50": {"blocks": [{"ruled": True, "fmt": "mixed"}], "align": [[1, 2]]}}
    assert layout_hints_diff(raw) == []
    per = from_layout_hints(raw)
    assert per[2] == {"cut": "off"}
    assert per[31]["blocks"] == [{"cols": 12}, {"cols": 12}]
    assert per[50]["blocks"] == [{"ruled": "irregular", "fmt": "mixed"}]


def test_chars_per_line_pages():
    from open_guji_cv.core.page_layout_compat import compile_book_fields, from_book_fields
    per = from_book_fields({"chars_per_line_pages": {"2-4": 14}})
    spec = load_spec([("册", {"pages": {str(p): e for p, e in per.items()}})])
    assert compile_book_fields(spec, sorted(per)) == {"chars_per_line_pages": {2: 14, 3: 14, 4: 14}}


def test_kinds_of_layer_new_and_old():
    import os
    from open_guji_cv.core.page_layout_compat import kinds_of_layer
    new = {"page_layout": {"pages": {"1": "cover", "3-5": "roster", "8": {"columns": {"2": "table"}}}}}
    assert kinds_of_layer(new) == {"cover": [1], "roster": [3, 4, 5], "table_cols": {8: [2]}}
    os.environ["GUJI_ALLOW_OLD_PAGE_SYNTAX"] = "1"
    try:
        assert kinds_of_layer({"page_kinds": {"cover": [1], "roster": ["3-5"]}}) == {"cover": [1], "roster": ["3-5"]}
    finally:
        os.environ.pop("GUJI_ALLOW_OLD_PAGE_SYNTAX")
