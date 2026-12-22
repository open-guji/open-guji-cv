from open_guji_cv.impl.table.cell_identity import cell_ref, migrate

SHA = "ab" * 32


def test_ref_stable_under_small_jitter():
    assert cell_ref(SHA, [100, 200, 148, 240]) == cell_ref(SHA, [101, 201, 147, 239])
    assert cell_ref(SHA, [100, 200, 148, 240]) != cell_ref("cd" * 32, [100, 200, 148, 240])


def test_migrate_same_cut_and_small_shift():
    old = [("a", [0, 0, 40, 40]), ("b", [0, 50, 40, 90])]
    new = [("A", [2, 1, 42, 41]), ("B", [0, 50, 40, 90])]
    mp, lost = migrate(old, new)
    assert mp == {"a": "A", "b": "B"} and lost == []


def test_split_merge_and_vanish_are_lost():
    old = [("a", [0, 0, 40, 80]), ("b", [100, 0, 140, 40]), ("c", [100, 50, 140, 90]), ("d", [300, 0, 340, 40])]
    new = [("a1", [0, 0, 40, 38]), ("a2", [0, 42, 40, 80]), ("bc", [100, 0, 140, 90])]
    mp, lost = migrate(old, new, min_iou=0.4)
    assert mp == {} and sorted(lost) == ["a", "b", "c", "d"]
