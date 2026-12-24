"""带戳读时没戳的图不认（执行机共享缓存里混着别的书同册号的图，2026-12-24）。"""
import numpy as np

from open_guji_cv.products.cache import ImageCache

A = np.full((4, 4), 10, np.uint8)
B = np.full((4, 4), 200, np.uint8)
KEY = "p0001c01s1"


def _build(img, calls):
    def f():
        calls.append(1)
        return img
    return f


def _read(path):
    import cv2
    return int(cv2.imread(str(path), 0)[0, 0])


def test_foreign_unstamped_image_is_rebuilt(tmp_path):
    ImageCache(tmp_path).put("001", "char_patch", KEY, A)          # 别的单写下、没落戳
    calls = []
    p = ImageCache(tmp_path).materialize("001", "char_patch", KEY, _build(B, calls), stamp="sha-b")
    assert calls == [1] and _read(p) == 200


def test_own_unstamped_image_is_reused(tmp_path):
    c, calls = ImageCache(tmp_path), []
    c.put("001", "char_patch", KEY, A)                             # 产出步跑着、还没落戳
    p = c.materialize("001", "char_patch", KEY, _build(B, calls), stamp="old")
    assert calls == [] and _read(p) == 10


def test_read_without_stamp_unchanged(tmp_path):
    ImageCache(tmp_path).put("001", "char_patch", KEY, A)
    assert ImageCache(tmp_path).get("001", "char_patch", KEY) is not None


def test_invalidate_page_drops_its_stamp(tmp_path):
    c = ImageCache(tmp_path)
    c.put("001", "char_patch", KEY, A, stamp="sha-a")
    c.invalidate("001", "char_patch", key_prefix="p0001")
    assert c.page_stamp("001", "char_patch", KEY) is None
    ImageCache(tmp_path).put("001", "char_patch", KEY, B)          # 别的单半途写下
    assert ImageCache(tmp_path).get("001", "char_patch", KEY, stamp="sha-a") is None
