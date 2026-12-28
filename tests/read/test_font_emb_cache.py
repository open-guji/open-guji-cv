"""`clustering/font_emb_cache.py` 单元测试（CV3 12-28）。"""
from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from open_guji_cv.clustering import font_emb_cache as FEC


class _FakeNet(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.calls: list[int] = []
        self.proj = torch.nn.Linear(64 * 64, 256, bias=False)
        torch.manual_seed(0)
        torch.nn.init.orthogonal_(self.proj.weight)

    def forward(self, x):
        self.calls.append(int(x.shape[0]))
        e = self.proj(x.reshape(x.shape[0], -1))
        return e, None, None


def _fake_load():
    net = _FakeNet().eval()
    return {"cnn": type("C", (), {"_net": net, "_dev": torch.device("cpu")})(), "net": net}


def test_store_disk_roundtrip_bit_identical(tmp_path):
    st1 = FEC.FontEmbStore(tag="t1", directory=tmp_path)
    rng = np.random.default_rng(7)
    v_a = rng.standard_normal((3, 256)).astype(np.float32)
    v_empty = np.zeros((0, 256), dtype=np.float32)
    st1.put("天", v_a)
    st1.put("𪚥", v_empty)
    assert st1.save() is True
    assert st1.save() is False  # no longer dirty

    st2 = FEC.FontEmbStore(tag="t1", directory=tmp_path)
    assert np.array_equal(st2.get("天"), v_a)
    got_empty = st2.get("𪚥")
    assert got_empty is not None and got_empty.shape == (0, 256)
    assert st2.get("地") is None


def test_warm_font_embs_dedups_and_caches_bit_identical(tmp_path, monkeypatch):
    L = _fake_load()
    net = L["net"]
    imgs_by_char = {
        "天": [np.full((64, 64), 1, dtype=np.uint8) for _ in range(3)],
        "地": [np.full((64, 64), 2, dtype=np.uint8) for _ in range(5)],
        "玄": [],
    }
    monkeypatch.setattr(FEC, "_render_char_imgs", lambda ch, files: imgs_by_char.get(ch, []))

    st = FEC.FontEmbStore(tag="w1", directory=tmp_path)
    n_new = FEC.warm_font_embs(L, ["天", "地", "天", "玄"], ["f1", "f2"], store=st, flush=True)
    assert n_new == 3
    # Fixed batch size=8 used for every forward call
    assert net.calls == [8]

    # Second warm hits L1 cache with zero new work
    calls_before = len(net.calls)
    assert FEC.warm_font_embs(L, ["天", "地", "玄"], ["f1", "f2"], store=st, flush=True) == 0
    assert len(net.calls) == calls_before

    # Reload from disk into fresh store and compare against direct fixed-batch inference
    st2 = FEC.FontEmbStore(tag="w1", directory=tmp_path)
    ref_tian = FEC._embed_fixed_batch(net, torch.device("cpu"), imgs_by_char["天"])
    ref_di = FEC._embed_fixed_batch(net, torch.device("cpu"), imgs_by_char["地"])
    assert np.array_equal(st2.get("天"), ref_tian)
    assert np.array_equal(st2.get("地"), ref_di)
    assert st2.get("玄").shape == (0, 256)


def test_cache_dir_disabled_by_env(monkeypatch):
    monkeypatch.setenv("GUJI_FONT_EMB_CACHE", "0")
    assert FEC.cache_dir() is None
