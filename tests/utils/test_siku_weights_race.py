"""siku_weights.local_dir：多进程同时第一次拼分片不许互相踩（12-22 #30842／#30844：个别进程编码器加载失败，其后每页都报 EncoderUnavailable）。"""
import multiprocessing as mp
import os

from open_guji_cv.utils import siku_weights


def _mk(root):
    src = root / "models" / "ctx_siku_v1"
    src.mkdir(parents=True)
    (src / "config.json").write_text("{}")
    (src / "vocab.txt").write_text("x" * 100)
    for i in range(4):
        (src / f"model.safetensors.part{i:03d}").write_bytes(bytes([i]) * 2_000_000)


def _go(root):
    os.environ["GUJI_CV_ROOT"] = str(root)
    d = siku_weights.local_dir()
    return (d / "model.safetensors").stat().st_size, (d / "config.json").read_text()


def test_concurrent_first_assembly_is_safe(tmp_path):
    _mk(tmp_path)
    with mp.get_context("fork").Pool(8) as p:
        res = set(p.map(_go, [tmp_path] * 32))
    assert res == {(8_000_000, "{}")}
    d = tmp_path / "models" / ".cache" / "ctx_siku_v1"
    assert (d / ".complete").is_file() and not list(d.glob("*.tmp"))


def test_second_call_skips_rewrite(tmp_path, monkeypatch):
    _mk(tmp_path)
    monkeypatch.setenv("GUJI_CV_ROOT", str(tmp_path))
    d = siku_weights.local_dir()
    m = (d / "model.safetensors").stat().st_mtime_ns
    assert siku_weights.local_dir() == d and (d / "model.safetensors").stat().st_mtime_ns == m


def test_no_shards_returns_none(tmp_path, monkeypatch):
    monkeypatch.setenv("GUJI_CV_ROOT", str(tmp_path))
    assert siku_weights.local_dir() is None
