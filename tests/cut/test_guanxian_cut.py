"""官衔页名单列列内切分（seg/guanxian_cut）与探测的宽带再分列（detectors/special_page._split_wide_bands）。数据自造。"""
import cv2
import numpy as np

from open_guji_cv.detectors.special_page import _split_wide_bands
from open_guji_cv.seg.guanxian_cut import cut_column


def _glyph(img, x0, y0, w, h):
    cv2.rectangle(img, (x0, y0), (x0 + w, y0 + h), 0, 6)
    cv2.line(img, (x0, y0 + h // 2), (x0 + w, y0 + h // 2), 0, 5)
    cv2.line(img, (x0 + w // 2, y0), (x0 + w // 2, y0 + h), 0, 5)


def _column(k, n, pitch=96, gap=18, chen_dx=62):
    """k 个官衔大字＋右下一个小字「臣」＋n 个人名大字，自上而下；返回列图与应有格数。"""
    h = 120 + (k + n) * pitch + 80
    img = np.full((h, 230), 255, np.uint8)
    y = 100
    for _ in range(k):
        _glyph(img, 40, y, 90, pitch - gap)
        y += pitch
    _glyph(img, 40 + chen_dx + 40, y + 6, 32, 34)  # 「臣」：小块，偏右
    y += 62
    for _ in range(n):
        _glyph(img, 44, y, 84, pitch - gap)
        y += pitch
    return img


def test_template_and_count_picked_from_ink():
    for k, n in ((7, 3), (5, 2), (4, 3)):
        got = cut_column(_column(k, n))
        assert got.template == (k, n), (k, n, got)
        assert len(got.items) == k + n + 1
        assert got.ok, got.why
        assert got.small == k
        ys = [it[0] for it in got.items]
        assert ys == sorted(ys)


def test_small_chen_box_is_right_of_its_neighbours():
    got = cut_column(_column(5, 3))
    chen = got.items[got.small]
    prev = got.items[got.small - 1]
    assert chen[1] > prev[1] + 40          # 「臣」框左缘在前一字框左缘右边
    assert (chen[3] - chen[1]) < 0.6 * (prev[3] - prev[1])     # 窄得多


def test_boxes_do_not_swallow_neighbours():
    got = cut_column(_column(7, 3))
    big = [it for j, it in enumerate(got.items) if j != got.small]
    for a, b in zip(big, big[1:]):
        assert a[2] - b[0] <= 0.2 * (a[2] - a[0])        # 相邻两字 y 重叠不到一成五


def test_blank_column_is_not_ok():
    got = cut_column(np.full((600, 200), 255, np.uint8))
    assert not got.ok and got.items == []


def test_wide_band_splits_at_valleys_only_when_much_wider_than_median():
    cnt = np.zeros(1000)
    for a, b in ((20, 140), (180, 300), (340, 460), (620, 760), (880, 990)):    # 五列，列间空 40px
        cnt[a:b] = 100
    one_band = [[20, 460], [620, 760], [880, 990]]           # 前三列被连成一带（探测的 min_gap 不够）
    got = _split_wide_bands(cnt, one_band)
    assert [tuple(b) for b in got][:3] == [(20, 139), (180, 299), (340, 459)] or len(got) == 5
    normal = [[20, 140], [180, 300], [340, 460]]
    assert _split_wide_bands(cnt, normal) == normal          # 没有宽带：原样


def test_centered_small_chen_picks_clean_template():
    """后汉书式：小「臣」居中、不偏右，字数拟合干净时不能被挤到别的模板。"""
    for k, n in ((5, 3), (4, 3)):
        got = cut_column(_column(k, n, chen_dx=0))
        assert got.template == (k, n), (k, n, got)
        assert len(got.items) == k + n + 1


def test_regroup_halves_moves_adjacent_half_back():
    from open_guji_cv.seg.guanxian_cut import _regroup_halves
    # 格 0、2 正常宽 90；格 1 只有左半（宽 30），右半（宽 60）落在格 2 里、紧贴格 1 右缘
    parts = [[0, 0, 0, 100, 90], [1, 110, 0, 200, 30], [2, 120, 31, 210, 91], [2, 215, 0, 300, 90], [3, 310, 0, 400, 90]]
    _regroup_halves(parts, k=9, p=95, m=4)
    assert [q[0] for q in parts] == [0, 1, 1, 2, 3]
