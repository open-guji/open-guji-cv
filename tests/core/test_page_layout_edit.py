from open_guji_cv.core.page_layout_compat import kinds_of_layer
from open_guji_cv.core.page_layout_edit import add_kind, add_page_params, remove_kind


def test_add_remove_kinds_and_params():
    d = {}
    assert add_kind(d, "roster", [3, 4, 5, 9]) == [3, 4, 5, 9]
    assert add_kind(d, "roster", [4]) == []                      # 已有不重加
    add_kind(d, "guanxian", [3])
    add_kind(d, "cover", [1])
    add_kind(d, "table", [20])
    assert d["page_layout"]["pages"]["20"] == {"preset": "table", "cut": "off"}
    assert kinds_of_layer(d) == {"cover": [1], "roster": [3, 4, 5, 9], "guanxian": [3], "table": [20]}
    assert remove_kind(d, "roster", [4]) == [4]
    assert kinds_of_layer(d)["roster"] == [3, 5, 9] and kinds_of_layer(d)["guanxian"] == [3]
    assert add_page_params(d, 3, {"cols": 7, "columns": {"1": "banxin"}}) == 2
    assert add_page_params(d, 3, {"cols": 8}) == 0                # 已写的不覆盖
    k = kinds_of_layer(d)
    assert k["banxin_cols"] == {3: [1]} and k["guanxian"] == [3]
