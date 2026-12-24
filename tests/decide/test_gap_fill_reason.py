"""align_ref gap_hint 命中的格（cell_ref_kind=gap）：参校有字、没对进链，不报整页／整列没对上（S01／S02），落 ref_gap；条件不齐仍 S01。"""
from open_guji_cv.steps.char_decide_reasons import Cell, _gap_ok_ids, build_context, classify


def _cells(n=12, gap=True):
    return [Cell(id=f"书:3:{1 + i // 6}:{i % 6 + 1}", char="人", ref=None, gap_fill=gap) for i in range(n)]


def test_gap_fill_cells_are_not_s01_s02_but_ref_gap():
    cs = _cells()
    x = build_context(cs)
    assert {classify(c, x) for c in cs} == {"ref_gap"}


def test_same_cells_without_gap_fill_stay_s01():
    cs = _cells(gap=False)
    x = build_context(cs)
    assert classify(cs[0], x) == "seg_page_unaligned"


def test_gap_fill_cells_do_not_count_toward_other_cells_page_total():
    gap, plain = _cells(12), [Cell(id=f"书:3:9:{i + 1}", char="人", ref=None) for i in range(4)]
    x = build_context(gap + plain)
    assert classify(plain[0], x) == "ref_gap"          # 本页真正没对上的只有 4 格，不到 PAGE_MIN／COL_MIN


def _col(spec):
    """spec: [(格号末段, 额外字段)] → 一列。"""
    return {"chars": [{"id": f"书:3:1:{t}", "slot": int("".join(c for c in t if c.isdigit())), **kw} for t, kw in spec]}


def test_gap_ok_ids_body_cells_in_clean_column():
    col = _col([("1", {}), ("2", {}), ("3", {})])
    assert _gap_ok_ids(col, {"书:3:1:2", "书:3:1:3"}, set(), set(), set()) == {"书:3:1:2", "书:3:1:3"}


def test_gap_ok_ids_rejects_jiazhu_and_neighbours():
    col = _col([("1", {}), ("2", {}), ("3", {}), ("4a", {}), ("5", {})])
    g = {f"书:3:1:{t}" for t in ("1", "2", "3", "4a", "5")}
    # 夹注半格本身、紧邻夹注的格不认；隔一格的认
    assert _gap_ok_ids(col, g, set(), set(), set()) == {"书:3:1:1", "书:3:1:2"}


def test_gap_ok_ids_rejects_shape_flags_near_and_column_seg_signals():
    col = _col([("1", {}), ("2", {}), ("3", {}), ("4", {})])
    g = {"书:3:1:1", "书:3:1:2", "书:3:1:3", "书:3:1:4"}
    assert _gap_ok_ids(col, g, {"书:3:1:3"}, set(), set()) == {"书:3:1:1"}            # 半截格：它和左右邻都不认
    bad = _col([("1", {"doubts": ["seg_defect"]}), ("2", {}), ("3", {})])
    assert _gap_ok_ids(bad, g, set(), set(), set()) == set()                          # 本列有切分疑问：整列不认
    bad2 = _col([("1", {}), ("2", {"evidence": {"seg_kind": "jiazhu_uneven"}})])
    assert _gap_ok_ids(bad2, g, set(), set(), set()) == set()


