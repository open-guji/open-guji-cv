"""R2 缺文件时从 GitHub 备用仓取回：索引、核 sha、关闭开关（用假的下载函数，不联网）。"""
import hashlib

from open_guji_cv.datastore import github_fallback as gf
from open_guji_cv.datastore.client import BlobCache


class _AllMissing:
    def fetch_blobs(self, shas, bucket="main", ext="png", skip_missing=False, **kw):
        for s in shas:
            yield s, None


def _patch(monkeypatch, files):
    idx = "".join(f"{hashlib.sha256(d).hexdigest()}\tp/{n}\tc0\n" for n, d in files.items())

    def fake_get(url, timeout=120):
        if gf.INDEX_FILE in url:
            return idx.encode()
        for n, d in files.items():
            if "/p/" + n + "?ref=" in url:
                return d
        raise OSError("404")
    monkeypatch.setattr(gf, "_get", fake_get)
    monkeypatch.setenv("GUJI_GITHUB_FALLBACK_REPOS", "o/r")


def test_fallback_fetches_and_checks_sha(tmp_path, monkeypatch):
    data = b"hello corpus"
    sha = hashlib.sha256(data).hexdigest()
    _patch(monkeypatch, {"a.txt": data})
    cache = BlobCache(tmp_path)
    got = cache.ensure(_AllMissing(), [sha], ext="txt")
    assert got["missing"] == [] and cache.has(sha)


def test_fallback_wrong_content_is_rejected(tmp_path, monkeypatch):
    sha = hashlib.sha256(b"right").hexdigest()
    _patch(monkeypatch, {"a.txt": b"right"})
    monkeypatch.setattr(gf, "_get", lambda url, timeout=120: (f"{sha}\tp/a.txt\tc0\n".encode() if gf.INDEX_FILE in url else b"wrong"))
    cache = BlobCache(tmp_path)
    assert cache.ensure(_AllMissing(), [sha], ext="txt")["missing"] == [sha]


def test_fallback_off_and_images_untouched(tmp_path, monkeypatch):
    data = b"x"
    sha = hashlib.sha256(data).hexdigest()
    _patch(monkeypatch, {"a.txt": data})
    monkeypatch.setenv("GUJI_GITHUB_FALLBACK", "0")
    assert BlobCache(tmp_path / "a").ensure(_AllMissing(), [sha], ext="txt")["missing"] == [sha]
    monkeypatch.delenv("GUJI_GITHUB_FALLBACK")
    assert BlobCache(tmp_path / "b").ensure(_AllMissing(), [sha], ext="png")["missing"] == [sha]
