"""不带戳写缓存时旧戳不能留着：旧戳配新图，带戳读会把来历不明的图当现行的认。"""
import numpy as np

from open_guji_cv.products.cache import ImageCache

IMG = np.zeros((4, 4), np.uint8)


def test_unstamped_put_drops_old_page_stamp(tmp_path):
    c = ImageCache(tmp_path)
    c.put("b", "char_patch", "p0001c01s1", IMG, stamp="v1")
    c.put("b", "char_patch", "p0001c01s2", IMG, stamp="v1")
    c.put("b", "char_patch", "p0002c01s1", IMG, stamp="v1")

    c.put("b", "char_patch", "p0001c01s1", IMG + 255)

    assert c.page_stamp("b", "char_patch", "p0001c01s1") is None
    assert not c.path("b", "char_patch", "p0001c01s2").exists()          # 同页旧图一起清
    assert ImageCache(tmp_path).get("b", "char_patch", "p0001c01s1", stamp="v1") is None
    assert ImageCache(tmp_path).get("b", "char_patch", "p0002c01s1", stamp="v1") is not None


def test_unstamped_put_bytes_drops_old_page_stamp(tmp_path):
    c = ImageCache(tmp_path)
    c.put("b", "column_image", "p0001c01", IMG, stamp="v1")
    c.put_bytes("b", "column_image", "p0001c01", b"x")
    assert ImageCache(tmp_path).get("b", "column_image", "p0001c01", stamp="v1") is None


def test_five_digit_page_key_does_not_drop_four_digit_page(tmp_path):
    cache = ImageCache(tmp_path)
    cache.put("b", "char_patch", "p0024c01s1", np.zeros((4, 4), np.uint8), stamp="S1")
    cache.put("b", "char_patch", "p00241c01s1", np.zeros((4, 4), np.uint8))
    assert cache.path("b", "char_patch", "p0024c01s1").exists()
    assert cache.page_stamp("b", "char_patch", "p0024") == "S1"
