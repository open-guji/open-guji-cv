"""大印压着的题署列按整理本字数摆字框（`seg/seal_fit`）。"""
import numpy as np

from open_guji_cv.seg import seal_fit as sf

PER = 119.0
CHARS = [(150, 245), (270, 360), (500, 600), (615, 700), (900, 1000)]      # 字距疏密不一


def _col(specks=0, seed=0, top=0, frame=False):
    g = np.full((1100, 130), 255, np.uint8)
    for a, b in CHARS:                                       # 田字：外框加十字，笔画宽 12
        g[a:b, 20:110] = 0
        m = (a + b) // 2
        for y0, y1 in ((a + 12, m - 6), (m + 6, b - 12)):
            for x0, x1 in ((32, 59), (71, 98)):
                g[y0:y1, x0:x1] = 255
    rng = np.random.default_rng(seed)
    for y, x in zip(rng.integers(top, 1090, specks), rng.integers(8, 122, specks)):      # 印泥点：3×3
        g[y:y + 3, x:x + 3] = 0
    if frame:
        g[:, 3:7] = 0                                         # 界行
        g[1085:1095] = 0                                      # 版框
    return g


def _near(got, tol=8):
    return got is not None and len(got) == len(CHARS) and all(
        abs(a - p) <= tol and abs(b - q) <= tol for (a, _l, b, _r), (p, q) in zip(got, CHARS))


def test_boxes_found_with_uneven_gaps():
    got = sf.fit(_col(), len(CHARS), PER)
    assert _near(got) and all(l <= 24 and r >= 106 for _a, l, _b, r in got)


def test_seal_specks_and_rules_are_not_characters():
    assert _near(sf.fit(_col(specks=250, frame=True), len(CHARS), PER))


def test_faint_residue_above_the_first_character_is_skipped():
    g = _col()
    g[20:26, 30:80] = 0                                       # 印上边的残条，像笔画但墨少
    assert _near(sf.fit(g, len(CHARS), PER))


def test_gives_up_when_it_cannot_tell():
    assert sf.fit(np.full((1100, 130), 255, np.uint8), 5, PER) is None      # 一点墨都没有
    assert sf.fit(_col()[:200], 5, PER) is None                              # 列太短摆不下
    assert sf.fit(_col(), 1, PER) is None


def test_wrong_count_is_refused_not_squeezed():
    """整理本少录一字：夹在中间的字被漏下时不认，交回原来的切法。"""
    g = _col()
    g[500:700] = 255
    g[515:600, 30:100] = 0                                     # 中间这个字小、离两边远：并不进邻字，只能漏下
    g[530:585, 50:80] = 255
    assert sf.fit(g, 3, PER) is None


def test_hairline_strokes_stay_inside_the_box():
    """比印泥点还细的一撇（宽 2）也是字的一部分，框要包住它。"""
    g = _col()
    for i in range(14):
        g[930 + i:932 + i, 19 - i:21 - i] = 0
    got = sf.fit(g, len(CHARS), PER)
    assert _near(got) and got[-1][1] <= 10


def test_seal_rim_leftovers_are_not_strokes():
    """印框的残线（粗、断、同一段没有别的笔画）不是笔画，不占字的名额：三國志 04:9:1 曾为它丢了列首的「欽」。"""
    g = _col()
    g[712:805, 90:116] = 0                                     # 两字之间的一段残线
    g[805:815, 90:116] = 0
    assert not sf.strokes(g, PER)[0][712:890].any()
    assert sf.strokes(g, PER)[0][615:700].any()                # 字旁边有墨的竖照留



def test_strokes_near_the_seal_bottom_stay():
    """压在印底边框上的字不能当印框去掉：旁边有笔画的横（「長」）、窄的碎笔（「參」头上的厶）都留（史記 34:2:6、23:2:4）。"""
    g = _col()
    g[615:700] = 255                                           # 外沿正好落在第 4 个字脚上
    for y in (620, 650, 690):                                  # 三道横，互不相连
        g[y:y + 14, 20:110] = 0
    s = sf.strokes(g, PER)[0]
    assert all(s[y:y + 14].any() for y in (620, 650, 690))
    g = _col()
    g[500:600] = 255
    g[502:540, 45:85] = 0
    g[556:600, 20:110] = 0
    assert sf.strokes(g, PER)[0][502:540].any()


def test_cleaned_column_keeps_thin_strokes():
    """去过印泥的列：笔画只剩 3 像素宽也是字，不再当印泥点磨掉。"""
    g = np.full((1100, 130), 255, np.uint8)
    for i, (a, b) in enumerate(CHARS):
        w = 3 if i in (0, 2) else 12
        m = (a + b) // 2
        for y in (a, m, b - w):
            g[y:y + w, 20:110] = 0
        for x in (20, 64, 110 - w):
            g[a:b, x:x + w] = 0
    assert not _near(sf.fit(g, len(CHARS), PER))
    assert _near(sf.fit(g, len(CHARS), PER, cleaned=True))


def test_detached_feet_are_taken_in():
    """字脚离字身有空（「兵」下两点、「參」的撇）：去过印的列收回框里，没去过印的照旧不收（分不清是不是印泥）。"""
    g = _col()
    g[375:395, 30:50] = 0                                      # 第 2 个字（270–360）下面的两点
    g[375:395, 80:100] = 0
    got = sf.fit(g, len(CHARS), PER, cleaned=True)
    assert got is not None and got[1][2] >= 394 and abs(got[2][0] - 500) <= 8
    far = _col()
    far[425:445, 30:50] = 0                                    # 离得远的墨不归它
    assert _near(sf.fit(far, len(CHARS), PER, cleaned=True))


def test_piece_between_two_boxes_goes_to_the_shorter_one():
    """两边都够得着的一截归缺了一截的那个字（史記 36:2「卷」的头，不给上面的「記」）。"""
    out = [[100, 20, 190, 110], [212, 20, 262, 110]]
    ink = np.zeros((300, 130), np.uint8)
    ink[194:208, 30:100] = 1
    sf._take_in(out, ink, PER)
    assert out == [[100, 20, 190, 110], [194, 20, 262, 110]]


def test_first_character_touching_the_column_top():
    """首字顶着列图上沿：不算框线切在墨上，不能丢了它去框印下面的残字（史記 31:2「欽」）。"""
    g = _col()[150:]
    g[1000:] = 255
    got = sf.fit(g, len(CHARS), PER, cleaned=True)
    assert got is not None and got[0][0] == 0 and abs(got[0][2] - 95) <= 8
