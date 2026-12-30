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
        return [[("聚", 0.57)] for _ in boxes]
    assert reader.recut(_cell(), 45.0, box, [[("聚", 0.55)]], look, _pairs()) == box


def test_glued_pair_inside_a_taller_stack_is_split():
    """一叠里只有一块是两个字粘着的（「齊」下面「悼惠」）：整叠换不成，单拆那一块。"""
    m = np.zeros((130, 60), bool)
    m[5:40, 10:50] = m[45:125, 10:50] = True

    def look(r, boxes):
        return [[("惠", 0.62)] if 30 <= b[3] - b[1] <= 50 else [("罳", 0.45)] for b in boxes]
    had = [[("罳", 0.45)]]
    r = m[5:125, 10:50]
    got = reader._halves(r, 50.0, (0, 40, 40, 120), had[0], look)
    assert len(got) == 2 and got[0][1] == 40 and got[1][3] == 120 and 70 <= got[0][3] <= 90
    assert reader._halves(r, 50.0, (0, 40, 40, 120), [("聚", 0.62)], look) == []      # 已经像一个字
    assert reader._halves(r, 80.0, (0, 40, 40, 120), had[0], look) == []     # 没高过一个字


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
    assert calls == [[b], tb, tb]                               # 正着、倒着都试拆一遍再比，定了倒的再拆


def test_rule_scrap_is_not_split_off_as_one():
    """「年」下面粘着一段格线：分成「年＋一」更像字，也不分；多出来的一块不像字的也不要。"""
    good, one, poor = [("年", 0.95)], [("一", 0.98)], [("聚", 0.4)]
    assert not reader._sound([good, one], 1, 1.2) and not reader._sound([one, good], 1, 1.2)
    assert not reader._sound([good, poor], 1, 1.8)
    assert reader._sound([good, good], 1, 1.8)
    assert reader._sound([good, one], 2, 1.2)                      # 块数没变，只是挪了切点


def test_rule_scraps_at_the_edge_of_an_empty_cell_are_dropped():
    """史記 11:159 的空格：左边框线断成几截，认出来是「圓」「川」「山」，都不像。"""
    scrap = [(27, 15, 37, 35), (27, 35, 57, 51), (27, 51, 59, 102), (60, 5, 64, 60)]
    said = [[("圓", 0.49)], [("日", 0.52)], [("川", 0.73)], [("卜", 0.76)]]
    assert reader.is_scrap(scrap, said, 866, 85.0)
    assert not reader.is_scrap(scrap, [*said[:1], [("日", 0.8)], *said[2:]], 866, 85.0)          # 有一个真像字
    assert not reader.is_scrap([(400, 15, 460, 75)], [[("聚", 0.4)]], 866, 85.0)                  # 不在边上：认不出的字，留着


def _two(gap: int) -> np.ndarray:
    """左右两个「字」：左边 40 宽，右边 40 宽，中间空 `gap`。"""
    m = np.zeros((60, 100 + gap), bool)
    m[10:50, 5:45] = m[10:50, 45 + gap:85 + gap] = True
    return m


def _wide(r, boxes):
    """宽不到 45 的是清清楚楚的「南」，别的不像字。"""
    return [[("南", 0.95)] if b[2] - b[0] <= 45 else [("聚", 0.5)] for b in boxes]


def test_two_side_by_side_in_one_box_are_parted():
    m, box = _two(2), (5, 10, 87, 50)
    got = sorted(reader.beside(m, 45.0, [box], [[("聚", 0.5)]], _wide))
    assert got == [(5, 10, 45, 50), (47, 10, 87, 50)]
    assert reader.beside(m, 45.0, [box], [[("聚", 0.9)]], _wide) == [box]                           # 认得的不动
    assert reader.beside(m, 45.0, [box], [[("聚", 0.5)]], lambda r, bs: [[("聚", 0.6)]] * len(bs)) == [box]


def test_clear_character_left_out_gets_a_box():
    m, left = _two(20), (5, 10, 45, 50)
    assert reader.missed(m, 45.0, [left], _wide) == [(65, 10, 105, 50)]
    assert reader.missed(m, 45.0, [left], lambda r, bs: [[("一", 0.98)]] * len(bs)) == []           # 像「一」的多半是格线
    assert reader.missed(m, 45.0, [left, (65, 10, 105, 50)], _wide) == []


def test_dim_character_left_out_needs_a_lead():
    """印得淡的字：一个字大小、比第二像的高出一截才补；越不像，要高出的越多。"""
    m, left = _two(20), (5, 10, 45, 50)

    def got(s, second, box=[(65, 10, 105, 50)]):
        return reader.missed(m, 45.0, [left], lambda r, bs: [[("行", s), ("竹", second)] if b in box else [] for b in bs])
    assert got(0.79, 0.70) == got(0.75, 0.62) == [(65, 10, 105, 50)]
    assert got(0.79, 0.73) == got(0.75, 0.66) == got(0.73, 0.40) == []


def test_two_left_out_side_by_side_get_two_boxes():
    m = np.zeros((60, 200), bool)
    m[10:50, 5:45] = True
    m[10:50, 100:182] = _two(2)[10:50, 5:87]
    assert sorted(reader.missed(m, 45.0, [(5, 10, 45, 50)], _wide)) == [(100, 10, 140, 50), (142, 10, 182, 50)]


def _one(r, boxes):
    return [[("一", 0.85)] for _ in boxes]


def test_wide_one_in_the_middle_gets_a_box():
    """居中的大「一」压在两排小字当中，没框上：离格子上下边够远、够厚，补一个框。"""
    m = np.zeros((200, 300), bool)
    m[60:78, 100:200] = True
    assert reader.missed(m, 50.0, [], _one, 0, 200) == [(100, 60, 200, 78)]
    assert reader.missed(m, 50.0, [], _one, 50, 200) == []                                          # 紧挨格子上边：多半是格线
    thin = np.zeros((200, 300), bool)
    thin[60:64, 100:200] = True
    assert reader.missed(thin, 50.0, [], _one, 0, 200) == []


def test_one_is_not_taken_from_a_boxed_character():
    """「十」的横画有一头露在框外，不是另一个「一」。"""
    m = np.zeros((200, 300), bool)
    m[60:78, 100:200] = m[30:120, 100:118] = True
    assert reader.missed(m, 50.0, [(95, 25, 125, 125)], _one, 0, 200) == []


def test_large_central_digit_needs_less_likeness():
    """「八」两笔的笔尖伸进左右小字的框里，整笔仍算没框住；居中的大数字像到八成就补。"""
    m = np.zeros((200, 300), bool)
    m[60:120, 100:142] = m[60:120, 158:200] = True

    def look(r, boxes):
        return [[("八", 0.86)] if b == (100, 60, 200, 120) else [("卜", 0.7)] for b in boxes]
    side = [(60, 60, 108, 120), (192, 60, 240, 120)]
    assert reader.missed(m, 50.0, side, look, 0, 200) == [(100, 60, 200, 120)]
    wide = np.pad(m, ((0, 0), (0, 300)))                                                            # 不在竖栏正中，照一般的门槛
    assert reader.missed(wide, 50.0, side, look, 0, 200) == []


def test_rule_remnant_boxed_as_one_is_dropped():
    """贴着格子下边、近旁没有字的一横是格线残段；窄格里「十一」的「一」也贴着下边，留着。"""
    b, one = (20, 180, 70, 190), [("一", 0.95)]
    assert reader._is_rule(b, one, [b], 50.0, 0, 195)
    assert not reader._is_rule(b, one, [b, (20, 120, 70, 170)], 50.0, 0, 195)
    assert not reader._is_rule((20, 100, 70, 110), one, [(20, 100, 70, 110)], 50.0, 0, 195)
    assert reader._is_rule(b, [("二", 0.95)], [b], 50.0, 0, 195)             # 虚线残段常认成「二」
    assert not reader._is_rule(b, [("王", 0.95)], [b], 50.0, 0, 195)
    tall = (20, 178, 70, 196)                                                 # 邻格的一笔伸进来：矮、又伸出格边，认成什么都不要
    assert reader._is_rule(tall, [("以", 0.6)], [tall, (20, 120, 70, 170)], 50.0, 0, 187)


def _number_cell():
    """「三十五月」竖着叠成一条：四个字各 40 高，笔画连着。"""
    m = np.zeros((170, 90), bool)
    m[5:165, 25:65] = True
    return m


def _number_look(r, boxes):
    """上下边和真的一个字对得上的，像那个字；别的都像「聚」。"""
    want = {(0, 40): "三", (40, 80): "十", (80, 120): "五", (120, 160): "月"}
    out = []
    for _, y0, _, y1 in boxes:
        c = next((c for (a, b), c in want.items() if abs(a - y0) <= 4 and abs(b - y1) <= 4), None)
        out.append([(c, 0.9)] if c else [("聚", 0.75), ("五", 0.4)])
    return out


def test_stacked_number_is_cut_by_how_numbers_read():
    """切点选错的一叠年月数：照「几十几月」断得通、又更像，就整叠换掉。"""
    wrong = [(25, 5, 65, 45), (25, 45, 65, 100), (25, 100, 65, 165)]
    reads = [[("三", 0.9)], [("聚", 0.75)], [("月", 0.75)]]
    got = reader.numbers(_number_cell(), 45.0, wrong, reads, _number_look)
    assert len(got) == 4 and all(abs(b[1] - y) <= 4 and abs(b[3] - y - 40) <= 4 for b, y in zip(got, (5, 45, 85, 125), strict=True))


def test_stack_that_is_no_number_is_left_alone():
    """断不成数的（没有一种断法接得上）、已经清清楚楚是一个数的，不动。"""
    m = _number_cell()
    text = [(25, 5, 65, 45), (25, 45, 65, 165)]
    assert reader.numbers(m, 45.0, text, [[("三", 0.9)], [("月", 0.75)]], lambda r, bs: [[("聚", 0.8)]] * len(bs)) == text
    good = [(25, 5, 65, 45), (25, 45, 65, 85), (25, 85, 65, 125), (25, 125, 65, 165)]

    def never(r, bs):
        raise AssertionError("不该再认")
    assert reader.numbers(m, 45.0, good, [[(c, 0.9)] for c in "三十五月"], never) == good


def test_clear_year_keeps_its_top_stroke():
    """头一块认不出、第二块清清楚楚是「月」：不能把「月」头上拆出一横来凑数。"""
    wrong = [(25, 5, 65, 85), (25, 85, 65, 165)]
    for s, n in ((0.95, 2), (0.7, 4)):
        assert len(reader.numbers(_number_cell(), 45.0, wrong, [[("聚", 0.6), ("十", 0.5)], [("月", s)]], _number_look)) == n


def test_no_new_one_on_top_of_a_number():
    """「月」头上一横不拆成「一」；这叠最上面一块原来就认成「一」的，照断。"""
    m = np.zeros((170, 90), bool)
    m[5:85, 25:65] = True

    def look(r, bs):
        return [[("一", 0.95)] if y0 <= 2 and 24 <= y1 <= 32 else [("月", 0.95)] if 24 <= y0 <= 32 and y1 >= 76 else [("聚", 0.3)] for _, y0, _, y1 in bs]
    old = [(25, 5, 65, 45), (25, 45, 65, 85)]
    assert reader.numbers(m, 45.0, old, [[("聚", 0.5), ("十", 0.4)], [("月", 0.5)]], look) == old
    got = reader.numbers(m, 45.0, old, [[("一", 0.5)], [("月", 0.5)]], look)
    assert len(got) == 2 and got[0][3] <= 37 and got[1][3] == 85


def test_lone_block_is_split_only_when_tall_and_clear_of_the_line():
    """「士」断成「十一」：够两个字高、又离下边远才断；「一」贴着下边的是格线，矮的多半是「七」。"""
    def look(r, bs):
        return [[("一", 0.95)] if b[3] - b[1] <= 14 and b[1] > 20 else [("十", 0.95)] if b[1] == 0 and 20 < b[3] < 40 else [("聚", 0.6)] for b in bs]
    m = np.zeros((120, 90), bool)
    m[10:56, 25:65] = True
    one, reads = [(25, 10, 65, 56)], [[("士", 0.8), ("十", 0.6)]]
    assert len(reader.numbers(m, 45.0, one, reads, look, 110)) == 2
    assert reader.numbers(m, 45.0, one, reads, look, 60) == one
    assert reader.numbers(m, 60.0, one, reads, look, 110) == one


def test_how_numbers_read():
    def ok(t):
        s = ""
        for c in t:
            s = None if s is None else reader._next(s, reader.norm(c))
        return bool(s)
    assert all(ok(t) for t in ("五", "十", "二十", "十二", "三十五月", "一月", "正月", "廿三"))
    assert not any(ok(t) for t in ("二一", "一十", "月五", "十十", "三十五五", "五正"))


def _halves(whole, half):
    def look(r, boxes):
        return [[(q[0][0], half if q[0][0] != "聚" else whole)] for q in _look(r, boxes)]
    return look


def test_two_glued_characters_need_less_gain():
    """高得像两个字的整块，拆开两半各像一个字：好一点就换；整块已经挺像一个字的不拆。"""
    box = [(10, 5, 50, 85)]
    assert len(reader.recut(_cell(), 45.0, box, [[("聚", 0.5)]], _halves(0.5, 0.58), _pairs())) == 2
    assert reader.recut(_cell(), 45.0, box, [[("聚", 0.62)]], _halves(0.5, 0.65), _pairs()) == box


def test_glued_block_that_cuts_upright_is_not_turned(monkeypatch):
    """粘成一块的正着认不出、倒过来碰巧像点什么，可是正着拆开就认得出：不倒。"""
    up = _cell()

    def look(name, views):
        return [[(c, p) if c != "聚" else ("暢", 0.43)] if m[7, 12] else [("率", 0.7)] for m, b in views for c, p in _look(m[5:, 10:], [(0, b[1] - 5, 1, b[3] - 5)])[0]]
    monkeypatch.setattr(reader, "read", look)
    monkeypatch.setattr(reader, "load_pairs", lambda _: _pairs())
    got = reader.recut_cells("x", "y", 45.0, [(up, [(10, 5, 50, 85)])])[0]
    assert len(got) == 2 and abs(min(b[3] for b in got) - 45) <= 3


def _four(good=0.9):
    """两行、每行两个字，左右上下都粘着；切成了上下两条横的。"""
    m = np.zeros((100, 110), bool)
    for x in (10, 54):
        for y in (8, 50):
            m[y:y + 40, x:x + 40] = True
    m[25:30, 50:54] = m[70:75, 50:54] = m[48:50, 25:30] = m[48:50, 70:75] = True

    def look(r, boxes):
        return [[("淮", good)] if abs(b[2] - b[0] - 41) <= 4 and abs(b[3] - b[1] - 41) <= 4 else [("聚", 0.5)] for b in boxes]
    return m, [(10, 8, 94, 48), (10, 48, 94, 90)], look


def test_glued_lines_are_laid_out_again():
    m, bs, look = _four()
    got = reader.lay_out(m, 45.0, bs, dict(zip(bs, look(m, bs), strict=True)), look, _pairs())
    assert len(got) == 4 and all(abs(b[2] - b[0] - 41) <= 4 and abs(b[3] - b[1] - 41) <= 4 for b in got)


def test_layout_kept_when_already_read_or_not_much_better():
    m, bs, look = _four(0.53)
    assert reader.lay_out(m, 45.0, bs, dict(zip(bs, look(m, bs), strict=True)), look, _pairs()) == bs
    m, bs, look = _four()
    assert reader.lay_out(m, 45.0, bs, {b: [("南", 0.9)] for b in bs}, look, _pairs()) == bs
    one = [(10, 8, 94, 90)]                                     # 只有一块的归 `recut`
    assert reader.lay_out(m, 45.0, one, {one[0]: [("聚", 0.4)]}, look, _pairs()) == one
