"""表格页列号 ≥100000（带×10000+行×100+格内列）：单位键、补丁键能解析。"""
from open_guji_cv.core.spec import column_key, parse_key
from open_guji_cv.products.alt_view import resolve_patch_key


def test_parse_key_big_col():
    assert parse_key("p0012c110105s3") == (12, 110105, 3)
    assert parse_key(column_key(12, 190101)) == (12, 190101, None)
    assert parse_key("p0012c03s5") == (12, 3, 5)      # 正文列不变


def test_patch_key_regex_accepts_big_col():
    from open_guji_cv.products import alt_view
    m = alt_view._PATCH_KEY_RE.match("p0012c110105s3")
    assert m and m.group(2) == "110105"


def test_order_columns():
    from open_guji_cv.clustering.ids import order_columns, table_col_parts, TABLE_COL_BASE, page_col_rank, reading_order_key, parse_id
    from open_guji_cv.impl.table.table_cut import TABLE_COL_BASE as B2, table_col_id
    assert TABLE_COL_BASE == B2
    assert table_col_parts(table_col_id(3, 12, 5)) == (3, 12, 5)
    assert order_columns([3, 1, 2]) == [1, 2, 3]                       # 正文页不看坐标
    t = [table_col_id(0, 1, 1), table_col_id(0, 1, 2), table_col_id(1, 1, 1)]
    mixed = [1, 2, *t]
    assert order_columns(mixed) == sorted(mixed)                        # 缺坐标：旧行为
    # 表带 0 在最右、正文列 1,2 居中、表带 1 最左
    assert order_columns(mixed, {1: 100, 2: 200}, {0: 0, 1: 300}) == [*t[:2], 1, 2, t[2]]
    rk = page_col_rank(mixed, {1: 100, 2: 200}, {0: 0, 1: 300})
    ids = [parse_id(f"b:5:{c}:1") for c in mixed]
    assert [i.col for i in sorted(ids, key=lambda i: reading_order_key(i, rk))] == [*t[:2], 1, 2, t[2]]
    assert [i.col for i in sorted(ids, key=reading_order_key)] == sorted(mixed)    # 不传＝旧行为


def test_strip_x_from_grid_asymmetric_mixed_page():
    """左右不对称半文半表页：右 body 带（正文列 1,2）、中间表带、左 body 带（正文列 3）。"""
    from open_guji_cv.clustering.ids import page_col_rank, strip_x_from_grid
    from open_guji_cv.impl.table.table_cut import table_col_id
    g = {"vlines": [{"a": 0}, {"a": 200}, {"a": 500}, {"a": 700}],      # 右上原点：a 小＝靠右
         "strips": [{"i": 0, "ia": 1, "ib": 0}, {"i": 1, "ia": 2, "ib": 1}, {"i": 2, "ia": 3, "ib": 2}]}
    sx = strip_x_from_grid(g)
    assert sx == {0: 0.0, 1: 200.0, 2: 500.0}
    t = [table_col_id(1, 1, 1), table_col_id(1, 1, 2), table_col_id(1, 2, 1)]    # 表带 = 中间带 i=1
    cols = [1, 2, 3, *t]
    rk = page_col_rank(cols, {1: 50, 2: 120, 3: 600}, sx)        # 正文 1、2 在右带内，3 在左带
    assert sorted(cols, key=rk.get) == [1, 2, *t, 3]
