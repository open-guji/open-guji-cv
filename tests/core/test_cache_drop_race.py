"""并行 worker 同时判到一页缓存过期：不许因为别人先删了而报 FileNotFoundError，也不许删掉别人刚写的新图（2026-12-24）。"""
import numpy as np

from open_guji_cv.products.cache import ImageCache

IMG = np.zeros((4, 4), np.uint8)
K1, K2 = "p0001_c00_s000", "p0001_c00_s001"


def _cache(tmp_path):
    c = ImageCache(tmp_path)
    c.put("b", "char_patch", K1, IMG, stamp="old")
    c.put("b", "char_patch", K2, IMG, stamp="old")
    return c


def test_file_removed_under_invalidate(tmp_path, monkeypatch):
    c = _cache(tmp_path)
    from pathlib import Path
    real = Path.is_file

    def gone_after_check(self):
        r = real(self)
        if r and self.suffix == ".png":
            self.unlink(missing_ok=True)      # 模拟别的进程抢先删掉
        return r

    monkeypatch.setattr(Path, "is_file", gone_after_check)
    assert c.get("b", "char_patch", K1, stamp="new") is None


def test_late_worker_keeps_fresh_image(tmp_path, monkeypatch):
    c = _cache(tmp_path)
    other = ImageCache(tmp_path)
    other.get("b", "char_patch", K1, stamp="new")
    other.put("b", "char_patch", K1, IMG, stamp="new")
    # 本进程在别人清页之前读到的是旧戳
    monkeypatch.setattr(c, "page_stamp", lambda *a: "old")
    c.get("b", "char_patch", K2, stamp="new")
    assert c.path("b", "char_patch", K1).exists()
