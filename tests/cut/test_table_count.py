"""年数、月数一格比一格多一：借左右邻格的数断开、定字（`impl/table/count`）。"""
import numpy as np

from open_guji_cv.impl.table import count, reader

n = count.norm


def _p(s):
    return count.parse([n(c) for c in s])


def test_parse_and_spell():
    assert _p("二十一月") == (21, True, 4) and _p("十徙燕") == (10, False, 1) and _p("三十") == (30, False, 2)
    assert _p("初王") is None and _p("月") is None
    assert all(_p(count.spell(v, m))[:2] == (v, m) for v in (1, 9, 10, 11, 20, 35, 99) for m in (True, False))


def test_neighbours_say_what_comes_next():
    at = [(1, 1, 2), (1, 2, 2), (1, 3, 2), (1, 2, 5), (2, 2, 2)]
    got = count.expect(at, [(20, True), None, (22, True), None, None])
    assert got[1] == [(21, True)] and got[3] == [] and got[4] == []


def _cells():
    """三格：左右两格是「二十」「二十二」，中间「二十一」最后一块连成了一个认不出的框。"""
    m = np.zeros((120, 90), bool)
    m[5:85, 25:65] = True
    side = [(25, 5, 65, 45), (25, 45, 65, 85)]
    ok = [[(n("二"), 0.9)], [(n("十"), 0.9)]]
    mid = [[(n("二"), 0.9)], [(n("士"), 0.7)]]
    return [(m, side, ok, 0, 110), (m, side, mid, 0, 110), (m, [*side, (25, 85, 65, 100)], [*ok, [(n("二"), 0.9)]], 0, 110)]


def _like(good):
    want = {n("二"): (5, 45), n("十"): (45, 69), n("一"): (69, 85)}

    def like(name, views, chars):
        return np.array([[good if c in want and abs(b[1] - want[c][0]) <= 3 and abs(b[3] - want[c][1]) <= 3 else 0.2 for c in chars] for _, b in views], np.float32)
    return like


def test_stack_is_cut_the_way_neighbours_count(monkeypatch):
    at = [(1, 1, 2), (1, 2, 2), (1, 3, 2)]
    monkeypatch.setattr(reader, "like", _like(0.9))
    got = reader.by_count("x", 45.0, _cells(), at)
    assert list(got) == [1] and len(got[1]) == 3 and abs(got[1][1][3] - 69) <= 3
    monkeypatch.setattr(reader, "like", _like(0.55))            # 照邻格断出来的不像：书上另有写法，不动
    assert reader.by_count("x", 45.0, _cells(), at) == {}


def test_cell_edge_below_the_picture(monkeypatch):
    """格子下边量出来比格图还低：不越界。"""
    monkeypatch.setattr(reader, "like", _like(0.9))
    cells = [(m, bs, rs, top, 140) for m, bs, rs, top, _ in _cells()]
    assert list(reader.by_count("x", 45.0, cells, [(1, 1, 2), (1, 2, 2), (1, 3, 2)])) == [1]


def test_number_left_of_a_state_name(monkeypatch):
    """最右一行是国名（「代」），数写在它左边：照样借邻格的数断开。"""
    cells = _cells()
    m, bs, rs, top, bot = cells[1]
    wide = np.zeros((120, 160), bool)
    wide[:, :90], wide[5:60, 100:150] = m, True
    cells[1] = (wide, [*bs, (100, 5, 150, 60)], [*rs, [(n("代"), 0.95)]], top, bot)
    monkeypatch.setattr(reader, "like", _like(0.9))
    got = reader.by_count("x", 45.0, cells, [(1, 1, 2), (1, 2, 2), (1, 3, 2)])
    assert list(got) == [1] and len(got[1]) == 4 and (100, 5, 150, 60) in got[1]


def test_nudge_only_picks_among_candidates():
    marks = [{n("二"): 2.0, n("三"): 2.1}, {n("十"): 2.5}]
    got = count.nudge(marks, (20, False))
    assert max(got[0], key=got[0].get) == n("二")
    assert count.nudge([{n("王"): 2.0}, {n("十"): 2.5}], (20, False)) == [{n("王"): 2.0}, {n("十"): 2.5}]


def test_stroke_joined_to_a_character_is_not_the_line():
    """「王」的末横细、离格线近，可是连着字、又不在格边上：留下；格边上连着字脚的线照去。"""
    from open_guji_cv.impl.table.table_cut import _strip_band
    ink, poly = np.zeros((120, 400), bool), np.ones((120, 400), np.uint8)
    poly[:4] = poly[-4:] = 0
    ink[40:104, 95:105] = True
    ink[104:108, 60:140] = True                 # 末横，厚 4，离格边 8
    assert _strip_band(ink, poly, 14, 21, 9, 150)[104:108, 70:130].all()
    ink[104:108] = False
    ink[40:112, 95:105] = True
    ink[111:115, 60:140] = True                 # 线，贴着格边
    assert not _strip_band(ink, poly, 14, 21, 9, 150)[111:115, 110:135].any()


def test_last_stroke_above_a_broken_line_comes_back():
    """「三」的末横贴着格子下边，格边还定得偏里：左右露出来的格线都比它靠外，就是字，整横给回来；和格线一样高的不给。"""
    from open_guji_cv.impl.table.table_cut import _last_strokes
    ink, poly = np.zeros((130, 400), bool), np.zeros((130, 400), np.uint8)
    poly[4:112] = 1
    ink[90:96, 80:120] = ink[106:111, 60:140] = True            # 中横、末横
    ink[118:122, 200:240] = ink[118:122, 260:300] = True        # 格线
    got = _last_strokes(ink, poly, 21, 150, 9)
    assert got[106:111, 60:140].all() and not got[:, 200:].any()
    ink[106:111] = False
    ink[118:122, 60:140] = True
    assert not _last_strokes(ink, poly, 21, 150, 9).any()


def test_untail_leaves_out_what_hangs_from_the_stroke_above():
    from open_guji_cv.impl.table.reader import _untail
    r = np.zeros((60, 60), bool)
    r[20:24, 0:6] = r[20:23, 54:60] = True          # 上一横两端垂下来的一点，贴着刀口
    r[25:55, 20:40] = True                          # 「月」
    assert _untail(8, r, 0, 20, 60, 60) == (20, 25, 40, 55)
    assert _untail(2, r, 0, 20, 60, 60) == (0, 20, 60, 55)


def test_spoken_fixes_a_number_that_does_not_read():
    def m(*cs):
        return [{n(c): s for c, s in q.items()} for q in cs]
    def f(*cs, want=()):
        q = m(*cs)
        return count.spoken(q, [max(x, key=x.get) for x in q], want)
    assert f({"三": .9}, {"一": .8, "十": .1}, {"二": .9}, {"月": .9}) == (32, True)
    assert f({"士": .8, "十": .75}, {"二": .9}) == (12, False)
    assert f({"二": .9}, {"十": .9}, {"徙": .9}) is None                     # 念得通
    assert f({"三": .9}, {"一": .9, "十": -.9}, {"二": .9}) is None          # 差太远
    assert f({"王": .9}, {"二": .9}) is None                                 # 候选里没有
    assert f({"二": .9}, {"士": .9, "十": .7}, {"七": .9}) == (27, False)      # 一格正好念成一个数
    assert f({"二": .9}, {"士": .9, "十": .7}, {"來": .9}) is None            # 后面还有字，不动
    assert f({"一": .9, "十": .8}, {"二": .9}, {"年": .9}) is None            # 「一｜二年侯……」是两句
    q = {"二": .9, "三": .85}, {"一": .9, "十": .8}, {"四": .9}
    assert f(*q) == (24, False) and f(*q, want=[(34, False)]) == (34, False)  # 差不多像的，挑邻格说的
