"""`core/page_layout`：页面分类与版面参数叠加的解析（第 1 步，不接入）。"""
import pytest

from open_guji_cv.core.page_layout import (
    PageLayoutError, effective_table, load_spec, resolve_page,
)


def spec(*layers):
    return load_spec([(f"L{i}", raw) for i, raw in enumerate(layers)])


def test_code_default_is_body_default_preset():
    r = resolve_page(spec(), 5)
    assert r["class"] == "body" and r["preset"] == "default"
    assert r.cut == "on"
    assert not r.explicit("class")


def test_class_shorthand_and_no_cut_classes():
    s = spec({"pages": {"1-3": "cover", "4": {"class": "custom"}}})
    assert resolve_page(s, 2)["class"] == "cover" and resolve_page(s, 2).cut == "off"
    assert resolve_page(s, 4).cut == "off"
    assert resolve_page(s, 4).explicit("class")
    s2 = spec({"pages": {"4": {"class": "custom", "cut": "on", "cols": 3}}})
    assert resolve_page(s2, 4).cut == "on"


def test_narrow_range_overrides_wide_fieldwise():
    s = spec({"default": {"cols": 8, "frame": "single"},
              "pages": {"21": {"cols": 9}, "14-21": {"rows": 20, "fmt": "mixed"}, "20-21": {"ruled": "lines"}}})
    r = resolve_page(s, 21)
    assert (r["cols"], r["rows"], r["fmt"], r["ruled"], r["frame"]) == (9, 20, "mixed", "lines", "single")
    assert r.source["cols"] == "L0.pages.21"
    assert r.source["rows"] == "L0.pages.14-21"
    assert resolve_page(s, 19)["cols"] == 8


def test_preset_then_explicit_and_narrow_preset_beats_wide_explicit():
    s = spec({"presets": {"jz": {"cols": 10, "fmt": "mixed", "note": {"big_min_w": 0.6}}},
              "pages": {"50-60": {"fmt": "plain", "rows": 12}, "54-60": {"preset": "jz", "rows": 13}}})
    r = resolve_page(s, 55)
    assert r["fmt"] == "mixed"            # 窄条目的预设盖住宽条目直接写的
    assert r["rows"] == 13 and r["cols"] == 10
    assert r.source["fmt"] == "L0.pages.54-60 预设 jz"
    assert resolve_page(s, 52)["fmt"] == "plain"


def test_preset_extends_and_cycle():
    s = spec({"presets": {"a": {"cols": 10, "marks": {"group_start": "○"}},
                          "b": {"extends": "a", "cols": 8}},
              "pages": {"1": {"preset": "b"}}})
    r = resolve_page(s, 1)
    assert r["cols"] == 8 and r["marks"] == {"group_start": "○"}
    s2 = spec({"presets": {"a": {"extends": "b"}, "b": {"extends": "a"}}, "pages": {"1": {"preset": "a"}}})
    with pytest.raises(PageLayoutError, match="循环"):
        resolve_page(s2, 1)


def test_builtin_presets():
    s = spec({"pages": {"1": {"preset": "table"}, "2": {"preset": "blank"}, "3": {"preset": "guanxian"}}})
    assert resolve_page(s, 1)["ruled"] == "grid"
    assert resolve_page(s, 2).cut == "off"
    assert resolve_page(s, 3)["frame"] == "none"


def test_map_params_merge_and_null_clears():
    s = spec({"default": {"marks": {"group_start": "○", "dot": "●"}, "cols": 8},
              "pages": {"5": {"marks": {"dot": None, "item_start": "一"}, "cols": None}}})
    r = resolve_page(s, 5)
    assert r["marks"] == {"group_start": "○", "item_start": "一"}
    assert r["cols"] is None and "清空" in r.source["cols"]


def test_layers_low_to_high():
    s = spec({"default": {"cols": 8}, "pages": {"1-100": {"rows": 20}}},
             {"default": {"cols": 10}, "pages": {"5": {"rows": 12}}})
    r = resolve_page(s, 5)
    assert r["cols"] == 10 and r["rows"] == 12
    assert resolve_page(s, 6)["rows"] == 20


def test_high_layer_preset_overrides_low_layer_preset_by_name():
    s = spec({"presets": {"p": {"cols": 8}}, "pages": {"1": {"preset": "p"}}},
             {"presets": {"p": {"cols": 9}}})
    assert resolve_page(s, 1)["cols"] == 9


def test_blocks_inherit_page_and_skip():
    s = spec({"default": {"cols": 8, "fmt": "mixed"},
              "pages": {"30": {"blocks": [{"cols": 3, "preset": "toc"}, {"kind": "skip"},
                                          {"preset": "roster", "columns": {"1-2": "banxin"}}]}}})
    r = resolve_page(s, 30)
    b0, b1, b2 = r.blocks
    assert b0["cols"] == 3 and b0["preset"] == "toc" and b0["fmt"] == "mixed"
    assert b1.cut == "off" and b1["cols"] == 8
    assert b2["rows"] == "variable" and b2.columns[2]["col_kind"] == "banxin"


def test_columns_inherit_and_override():
    s = spec({"pages": {"112": {"cols": 10, "columns": {"1-5": {"col_kind": "table"}, "5": {"col_kind": "body"}}}}})
    r = resolve_page(s, 112)
    assert r.columns[1]["col_kind"] == "table" and r.columns[1]["cols"] == 10
    assert r.columns[5]["col_kind"] == "body"          # 窄的盖宽的
    assert 6 not in r.columns


def test_list_ops():
    s = spec({"default": {"splits": [100, 200]}, "pages": {"3": {"splits": {"+": [300], "-": [100]}}}})
    assert resolve_page(s, 3)["splits"] == [200, 300]


@pytest.mark.parametrize("raw, msg", [
    ({"pages": {"1": {"colz": 8}}}, "不认参数"),
    ({"pages": {"1": {"cols": 0}}}, "正整数"),
    ({"pages": {"1": {"fmt": "dual"}}}, "只认"),
    ({"pages": {"1": {"class": "uncertain"}}}, "页类只认"),
    ({"pages": {"1": {"preset": "nope"}}}, "没有预设"),
    ({"pages": {"9-3": {"cols": 8}}}, "页号"),
    ({"pages": {"1": {"note": {"big": 1}}}}, "note"),
    ({"default": {"blocks": []}}, "blocks"),
    ({"bogus": {}}, "只认 presets"),
    ({"presets": {"x": {"extends": "y"}}}, "extends"),
])
def test_errors(raw, msg):
    with pytest.raises(PageLayoutError, match=msg):
        spec(raw)


def test_effective_table_shape():
    s = spec({"pages": {"2": {"cols": 7}}})
    t = effective_table(s, [2])
    assert t[2]["cols"] == [7, "L0.pages.2"]
    assert t[2]["class"] == ["body", "代码缺省"]


def test_classify_config_beats_auto():
    from open_guji_cv.core.page_layout import AUTO_TYPE_MAP, classify
    from open_guji_cv.clustering.page_type import PAGE_TYPES
    assert set(AUTO_TYPE_MAP) == set(PAGE_TYPES)               # 自动页型每一种都有去处
    s = spec({"pages": {"3": {"preset": "toc"}, "4": "cover"}})
    assert classify("uncertain") == {"class": "custom", "class_from": "自动", "preset": None, "preset_from": "自动"}
    assert classify("roster", resolve_page(s, 9))["preset"] == "roster"
    c = classify("roster", resolve_page(s, 3))
    assert (c["class"], c["class_from"], c["preset"], c["preset_from"]) == ("body", "自动", "toc", "配置")
    assert classify("body", resolve_page(s, 4))["class"] == "cover"
    assert classify(None)["class_from"] == "缺省"


def test_string_shorthand_class_or_preset():
    s = spec({"pages": {"1": "cover", "3-5": "roster"}})
    assert resolve_page(s, 1)["class"] == "cover"
    r = resolve_page(s, 4)
    assert r["class"] == "body" and r["preset"] == "roster" and r["roster"] == "on"
