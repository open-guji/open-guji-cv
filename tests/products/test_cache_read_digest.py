"""读列图时核内容摘要（纳兰词 172:6：页戳对、图是脏的，只比戳认不出来）。"""
import numpy as np

from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.image_digest import page_digest


def _img(v):
    return np.full((8, 4), v, np.uint8)


def _page(root, kind="column_image"):
    c = ImageCache(root)
    keys = ["p0001c01", "p0001c02"]
    for i, k in enumerate(keys):
        c.put("b", kind, k, _img(10 + i), stamp="s")
    stamp = "s+" + page_digest(c, "b", kind, "p0001")
    c.set_page_stamp("b", kind, "p0001", stamp)
    return keys, stamp


def test_clean_page_is_served(tmp_path):
    keys, stamp = _page(tmp_path)
    other = ImageCache(tmp_path)
    assert all(other.get("b", "column_image", k, stamp=stamp) for k in keys)


def test_dirty_page_is_not_served_until_rewritten(tmp_path, capsys):
    keys, stamp = _page(tmp_path)
    dirty = ImageCache(tmp_path).path("b", "column_image", keys[0])
    from open_guji_cv.utils.image_io import imwrite
    imwrite(dirty, _img(200))
    c = ImageCache(tmp_path)
    assert c.get("b", "column_image", keys[0], stamp=stamp) is None
    assert c.get("b", "column_image", keys[1], stamp=stamp) is None
    assert dirty.exists()                       # 只是不认，不删
    assert "摘要不符" in capsys.readouterr().err
    c.put("b", "column_image", keys[0], _img(10), stamp=stamp)
    assert c.get("b", "column_image", keys[0], stamp=stamp) is not None
    assert ImageCache(tmp_path).get("b", "column_image", keys[1], stamp=stamp) is not None


def test_stamp_without_digest_is_served_with_one_note(tmp_path, capsys):
    c = ImageCache(tmp_path)
    c.put("b", "column_raw", "p0001c01", _img(1), stamp="s")
    other = ImageCache(tmp_path)
    assert other.get("b", "column_raw", "p0001c01", stamp="s") is not None
    assert other.get("b", "column_raw", "p0001c01", stamp="s") is not None
    assert capsys.readouterr().err.count("没记图摘要") == 1
