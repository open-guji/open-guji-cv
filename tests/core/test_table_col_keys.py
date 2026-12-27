"""表格页列号（块×1000000＋表格行×10000＋表格列×100＋短行）：编码、读序，单位键、补丁键能解析。"""
import pytest

from open_guji_cv.core.spec import column_key, parse_key
from open_guji_cv.products.alt_view import resolve_patch_key


def test_parse_key_big_col():
    assert parse_key("p0012c1020301s3") == (12, 1020301, 3)
    assert parse_key(column_key(12, 9990101)) == (12, 9990101, None)
    assert parse_key("p0012c03s5") == (12, 3, 5)      # 正文列不变


def test_patch_key_regex_accepts_big_col():
    from open_guji_cv.products import alt_view
    m = alt_view._PATCH_KEY_RE.match("p0012c1020301s3")
    assert m and m.group(2) == "1020301"


def test_order_columns():
    from open_guji_cv.clustering.ids import order_columns, table_col_parts, TABLE_COL_BASE, page_col_rank, reading_order_key, parse_id
    from open_guji_cv.core.table_cols import table_band_key, table_col_id
    assert table_col_id(1, 2, 3, 1) == 1020301 > TABLE_COL_BASE and table_band_key(1020301) == 102
    assert table_col_parts(table_col_id(3, 12, 5, 7)) == (3, 12, 5, 7)
    assert order_columns([3, 1, 2]) == [1, 2, 3]                       # 正文页不看坐标
    t = [table_col_id(1, 1, 1, 1), table_col_id(1, 1, 2, 1), table_col_id(1, 2, 1, 1)]
    mixed = [1, 2, *t]
    assert order_columns(mixed) == sorted(mixed)                        # 缺坐标：旧行为
    # 第一竖栏在最右、正文列 1,2 居中、第二竖栏最左
    assert order_columns(mixed, {1: 100, 2: 200}, {101: 0, 102: 300}) == [*t[:2], 1, 2, t[2]]
    rk = page_col_rank(mixed, {1: 100, 2: 200}, {101: 0, 102: 300})
    ids = [parse_id(f"b:5:{c}:1") for c in mixed]
    assert [i.col for i in sorted(ids, key=lambda i: reading_order_key(i, rk))] == [*t[:2], 1, 2, t[2]]
    assert [i.col for i in sorted(ids, key=reading_order_key)] == sorted(mixed)    # 不传＝旧行为


def test_strip_x_from_grid_asymmetric_mixed_page():
    """左右不对称半文半表页：右 body 带（正文列 1,2）、中间表带、左 body 带（正文列 3）。"""
    from open_guji_cv.clustering.ids import page_col_rank, strip_x_from_grid
    from open_guji_cv.core.table_cols import table_col_id
    g = {"vlines": [{"a": 0}, {"a": 200}, {"a": 500}, {"a": 700}],      # 右上原点：a 小＝靠右
         "strips": [{"i": 0, "kind": "body", "ia": 1, "ib": 0}, {"i": 1, "kind": "table", "tab": 1, "row": 1, "ia": 2, "ib": 1},
                    {"i": 2, "kind": "body", "ia": 3, "ib": 2}]}
    sx = strip_x_from_grid(g)
    assert sx == {101: 200.0}
    t = [table_col_id(1, 1, 1, 1), table_col_id(1, 1, 1, 2), table_col_id(1, 1, 2, 1)]
    cols = [1, 2, 3, *t]
    rk = page_col_rank(cols, {1: 50, 2: 120, 3: 600}, sx)        # 正文 1、2 在右带内，3 在左带
    assert sorted(cols, key=rk.get) == [1, 2, *t, 3]


def test_table_col_id_overflow_and_old_grid():
    from open_guji_cv.core.table_cols import is_table_col, strip_at, table_col_id, table_col_parts
    for bad in ((0, 1, 1, 1), (10, 1, 1, 1), (1, 100, 1, 1), (1, 1, 100, 1), (1, 1, 1, 100), (1, 1, 1, 0)):
        with pytest.raises(ValueError):
            table_col_id(*bad)
    assert table_col_id(1, 99, 99, 99) < table_col_id(2, 1, 1, 1)
    assert not is_table_col(110105)                                     # 旧编码的号不再算表格列
    with pytest.raises(ValueError):
        table_col_parts(12)
    assert strip_at({"i": 2}) == (1, 3) and strip_at({"i": 2, "tab": 2, "row": 1}) == (2, 1)    # 12-27 以前的 table_grid 没有 tab／row


def test_no_hardcoded_table_col_base():
    """表格列号的起点只在 core/table_cols 定一处。"""
    import re
    from pathlib import Path
    import open_guji_cv
    root = Path(open_guji_cv.__file__).parent
    bad = [str(p.relative_to(root)) for p in root.rglob("*.py")
           if p.name != "table_cols.py" and re.search(r"(col|group\(\d\)\))\s*(>=|<)\s*1_?0{2}_?0{3}", p.read_text(encoding="utf-8"))]
    assert not bad, bad
