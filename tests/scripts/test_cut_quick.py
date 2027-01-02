"""切分快速回归 `scripts/cut_quick.py` 的判语：退步要抓住，没变的不许误报。"""
import scripts.cut_quick as Q


def _cell(y0, y1, kind="char", sub=None):
    return {"kind": kind, "sub": sub, "x0": 0, "x1": 100, "y0": y0, "y1": y1}


def _ch(key, y0, y1, slot=1):
    return {"patch_key": key, "slot": slot, "sub": None, "bbox_col": [0, y0, 90, y1], "bbox_page": [500, y0, 590, y1]}


def test_moved_counts_pixels_and_cell_count():
    a = [_cell(0, 100), _cell(100, 200)]
    assert Q.moved(a, [_cell(0, 100), _cell(100, 200)]) == 0
    assert Q.moved(a, [_cell(0, 106), _cell(106, 200)]) == 6
    assert Q.moved(a, a[:1]) == float("inf")
    assert Q.moved(a, [_cell(0, 100), _cell(100, 200, "jiazhu_a", "a")]) == float("inf")
    assert Q.box_moved([_ch("a", 0, 90)], [_ch("a", 3, 90)]) == 3


def test_read_right_uses_each_patch_once():
    gold = [{"char": "史", "box": [500, 0, 590, 90]}, {"char": "記", "box": [500, 100, 590, 190]}]
    tops = {"a": [["史", 0.9]], "b": [["記", 0.9]], "c": [["言", 0.4]]}
    assert Q.read_right([_ch("a", 0, 90), _ch("b", 100, 190, 2)], tops, gold) == 2
    assert Q.read_right([_ch("a", 0, 190)], tops, gold) == 1          # 两字并成一块，只能算一个
    assert Q.read_right([_ch("a", 0, 90), _ch("c", 100, 190, 2)], tops, gold) == 1


def test_verdict():
    r = lambda **k: Q.verdict({"exact": [None, None], **k})           # noqa: E731
    assert r(exact=[True, False]) == "退步"
    assert r(exact=[False, True]) == "变好"
    assert r(right=[9, 7]) == "退步"
    assert r(exact=[False, True], right=[9, 7]) == "要看"
    assert r(exact=[True, True], conf=[0.9, 0.2]) == "持平"
    assert r(conf=[0.9, 0.7]) == "可疑"
    assert r(conf=[0.9, 0.88]) == "持平"
    assert r() == "要看"


def test_same_code_key_ignores_docs(tmp_path):
    import subprocess
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)   # noqa: E731
    git("init", "-q")
    (tmp_path / "open_guji_cv").mkdir()
    (tmp_path / "open_guji_cv" / "a.py").write_text("x = 1\n")
    k = Q.code_key(tmp_path)
    (tmp_path / "README.md").write_text("doc\n")
    assert Q.code_key(tmp_path) == k
    (tmp_path / "open_guji_cv" / "a.py").write_text("x = 2\n")
    assert Q.code_key(tmp_path) != k
