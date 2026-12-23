from open_guji_cv.impl.table.cell_position_check import position_key, match_positions

SHA = "ab" * 32


def test_ref_stable_under_small_jitter():
    assert position_key(SHA, [100, 200, 148, 240]) == position_key(SHA, [101, 201, 147, 239])
    assert position_key(SHA, [100, 200, 148, 240]) != position_key("cd" * 32, [100, 200, 148, 240])


def test_match_positions_same_cut_and_small_shift():
    old = [("a", [0, 0, 40, 40]), ("b", [0, 50, 40, 90])]
    new = [("A", [2, 1, 42, 41]), ("B", [0, 50, 40, 90])]
    mp, lost = match_positions(old, new)
    assert mp == {"a": "A", "b": "B"} and lost == []


def test_split_merge_and_vanish_are_lost():
    old = [("a", [0, 0, 40, 80]), ("b", [100, 0, 140, 40]), ("c", [100, 50, 140, 90]), ("d", [300, 0, 340, 40])]
    new = [("a1", [0, 0, 40, 38]), ("a2", [0, 42, 40, 80]), ("bc", [100, 0, 140, 90])]
    mp, lost = match_positions(old, new, min_iou=0.4)
    assert mp == {} and sorted(lost) == ["a", "b", "c", "d"]
