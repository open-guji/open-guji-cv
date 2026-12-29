"""切完认一遍、认不出的换切点再认（`impl/table/reader.py`）。认字用假的，只查换不换、换成什么。"""
import numpy as np

from open_guji_cv.impl.table import reader
from open_guji_cv.impl.table.read_order import BOS, EOS, Pairs

CHARS = BOS + EOS + "淮南聚十"


def _pairs() -> Pairs:
    n, ix = len(CHARS), {c: i for i, c in enumerate(CHARS)}
    bi = np.array([ix["淮"] * n + ix["南"]])
    return Pairs(CHARS, np.array([100, 100, 50, 60, 5, 80]), (bi, np.array([45])), (np.array([0]), np.array([0])))


def _cell() -> np.ndarray:
    """上下两个「字」，中间笔画连着：上 40 高、下 40 高。"""
    m = np.zeros((90, 60), bool)
    m[5:45, 10:50] = True
    m[45:85, 14:46] = True
    m[43:47, 10:14] = False
    return m


def _look(r, boxes):
    """整块像什么都不像；上半块像「淮」，下半块像「南」，别的切法更不像。"""
    out = []
    for x0, y0, x1, y1 in boxes:
        h = y1 - y0
        if y0 <= 3 and abs(h - 40) <= 3:
            out.append([("淮", 0.9)])
        elif abs(y0 - 40) <= 3 and abs(h - 40) <= 3:
            out.append([("南", 0.9)])
        else:
            out.append([("聚", 0.5)])
    return out


def test_unread_box_is_cut_in_two():
    got = reader.recut(_cell(), 45.0, [(10, 5, 50, 85)], [[("聚", 0.52)]], _look, _pairs())
    assert len(got) == 2
    (a, b) = sorted(got, key=lambda q: q[1])
    assert abs(a[3] - 45) <= 3 and abs(b[1] - 45) <= 3 and b[3] == 85


def test_read_box_is_left_alone():
    box = [(10, 5, 50, 85)]
    assert reader.recut(_cell(), 45.0, box, [[("聚", 0.9)]], _look, _pairs()) == box


def test_small_gain_changes_nothing():
    box = [(10, 5, 50, 85)]

    def look(r, boxes):
        return [[("聚", 0.6)] for _ in boxes]
    assert reader.recut(_cell(), 45.0, box, [[("聚", 0.55)]], look, _pairs()) == box


def test_one_character_is_not_cut_into_strokes():
    """认不出的单个字（少见字）：碎成一条条横画各自都像「十」，也不拆。"""
    m = np.zeros((60, 60), bool)
    for y in range(5, 55, 10):
        m[y:y + 7, 10:50] = True
    box = [(10, 5, 50, 52)]

    def look(r, boxes):
        return [[("十", 0.95)] if b[3] - b[1] <= 8 else [("聚", 0.4)] for b in boxes]
    assert reader.recut(m, 50.0, box, [[("聚", 0.4)]], look, _pairs()) == box


def test_only_the_stack_is_recut_and_neighbour_stays():
    """右边一条是认得的字，框原样留着；两条各算各的。"""
    m = np.zeros((90, 130), bool)
    m[:, :60] = _cell()
    m[10:50, 75:115] = True
    side = (75, 10, 115, 50)
    got = reader.recut(m, 45.0, [(10, 5, 50, 85), side], [[("聚", 0.5)], [("十", 0.95)]], _look, _pairs())
    assert side in got and len(got) == 3


def test_upside_down_cell_is_turned_before_reading(monkeypatch):
    m, b, calls = _cell()[::-1, ::-1].copy(), (10, 5, 50, 85), []
    t, tb = reader._turn(m, [b])
    assert np.array_equal(reader._turn(t, tb)[0], m) and reader._turn(t, tb)[1] == [b]
    monkeypatch.setattr(reader, "load_pairs", lambda name: _pairs())
    monkeypatch.setattr(reader, "read", lambda name, views: [[("淮", 0.9)] if r[8, 12] else [("聚", 0.4)] for r, _ in views])   # 正着才认得
    monkeypatch.setattr(reader, "recut", lambda r, em, bs, *_: calls.append(bs) or bs)
    assert reader.recut_cells("x", "y", 45.0, [(m, [b])]) == [[b]]
    assert calls == [tb]


def test_rule_scrap_is_not_split_off_as_one():
    """「年」下面粘着一段格线：分成「年＋一」更像字，也不分；多出来的一块不像字的也不要。"""
    good, one, poor = [("年", 0.95)], [("一", 0.98)], [("聚", 0.4)]
    assert not reader._sound([good, one], 1, 1.2) and not reader._sound([one, good], 1, 1.2)
    assert not reader._sound([good, poor], 1, 1.8)
    assert reader._sound([good, good], 1, 1.8)
    assert reader._sound([good, one], 2, 1.2)                      # 块数没变，只是挪了切点
