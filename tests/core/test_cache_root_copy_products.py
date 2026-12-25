"""副本产物目录没配缓存目录时，不许落到共享缓存（纳兰词 172:6）。"""
from open_guji_cv.core.workspace import cache_root


def _env(monkeypatch, tmp_path, **kw):
    for k in ("GUJI_PRODUCTS_DIR", "GUJI_CACHE_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GUJI_WORKSPACE", str(tmp_path / "ws"))
    (tmp_path / "ws").mkdir(exist_ok=True)
    for k, v in kw.items():
        monkeypatch.setenv(k, str(v))


def test_copy_products_dir_gets_its_own_cache(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, GUJI_PRODUCTS_DIR=tmp_path / "trial")
    assert cache_root() == (tmp_path / "cache-trial").resolve()


def test_default_products_dir_keeps_shared_cache(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    shared = cache_root()
    monkeypatch.setenv("GUJI_PRODUCTS_DIR", str(tmp_path / "ws" / "products"))
    assert cache_root() == shared


def test_explicit_cache_dir_wins(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path, GUJI_PRODUCTS_DIR=tmp_path / "trial", GUJI_CACHE_DIR=tmp_path / "c")
    assert cache_root().resolve() == (tmp_path / "c").resolve()
