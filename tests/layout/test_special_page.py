import numpy as np
from open_guji_cv.detectors.special_page import classify_special, classify_zhiming, page_features

XS = [100 + 150 * i for i in range(9)]


def _page():
    g = np.full((2700, 1500), 255, np.uint8)
    for x in XS:
        g[100:2600, x:x + 4] = 0
    return g


def test_table_by_long_hlines():
    g = _page()
    for y in (500, 900, 1300, 1700, 2100):
        g[y:y + 4, XS[0]:XS[-1]] = 0
    f = page_features(g, 100, 2600, XS)
    assert f["hl"] >= 5 and classify_special(f) == "table"


def test_roster_short_columns():
    g = _page()
    for a, b in zip(XS[:-1], XS[1:]):
        for y in range(300, 1200, 60):
            g[y:y + 40, a + 40:b - 40] = 0
    f = page_features(g, 100, 2600, XS)
    assert classify_special(f) == "roster"


def test_body_full_columns_and_blank():
    g = _page()
    for a, b in zip(XS[:-1], XS[1:]):
        for y in range(200, 2500, 60):
            g[y:y + 40, a + 40:b - 40] = 0
    assert classify_special(page_features(g, 100, 2600, XS)) == "body"
    assert classify_special(page_features(_page(), 100, 2600, XS)) == "body"   # 空栏页不是职名页


def test_zhiming_sparse_full_columns():
    g = _page()
    for a, b in zip(XS[:-1], XS[1:]):
        for y in range(200, 2500, 300):      # 疏字：字间大空隙，写到框底
            g[y:y + 80, a + 40:b - 40] = 0
    f = page_features(g, 100, 2600, XS)
    assert classify_zhiming(f)
    assert classify_special(f) == "body"      # 旧判据不认，旧键行为不变


def test_zhiming_not_body_nor_short_columns_nor_blank():
    g = _page()
    for a, b in zip(XS[:-1], XS[1:]):
        for y in range(200, 2500, 60):
            g[y:y + 40, a + 40:b - 40] = 0
    assert not classify_zhiming(page_features(g, 100, 2600, XS))        # 密排正文
    g2 = _page()
    for a, b in zip(XS[:-1], XS[1:]):
        for y in range(300, 1200, 300):
            g2[y:y + 80, a + 40:b - 40] = 0
    assert not classify_zhiming(page_features(g2, 100, 2600, XS))       # 列短（目录类）
    assert not classify_zhiming(page_features(_page(), 100, 2600, XS))  # 空栏
    assert not classify_zhiming(None)
